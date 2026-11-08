import sqlite3
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import initialize_database
from app.main import create_app


ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_EXPORT_DIR = ROOT_DIR / "frontend" / "out"


class StaticAssetParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.assets: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        asset = attributes.get("src") if tag == "script" else attributes.get("href")
        if asset and asset.startswith("/_next/static/"):
            self.assets.append(asset)


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    return tmp_path / "data" / "pm.sqlite3"


@pytest.fixture
def client(database_path: Path) -> Iterator[TestClient]:
    application = create_app(FRONTEND_EXPORT_DIR, database_path)
    with TestClient(application) as test_client:
        yield test_client


def test_initializes_and_seeds_database_once(
    client: TestClient, database_path: Path
) -> None:
    assert database_path.is_file()
    board = client.get("/api/board").json()

    assert [column["id"] for column in board["columns"]] == [
        "col-backlog",
        "col-discovery",
        "col-progress",
        "col-review",
        "col-done",
    ]
    assert board["columns"][0]["cardIds"] == ["card-1", "card-2"]
    assert len(board["cards"]) == 8

    with sqlite3.connect(database_path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        password_hash = connection.execute(
            "SELECT password_hash FROM users WHERE username = 'user'"
        ).fetchone()[0]
        assert password_hash.startswith("pbkdf2_sha256$")
        assert password_hash != "password"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_board_mutations_persist_and_keep_order(client: TestClient) -> None:
    renamed = client.patch(
        "/api/columns/col-backlog",
        json={"title": "Ready"},
    )
    assert renamed.status_code == 200
    assert renamed.json() == {"id": "col-backlog", "title": "Ready"}

    created = client.post(
        "/api/columns/col-backlog/cards",
        json={"title": "New task", "details": "Created through the API."},
    )
    assert created.status_code == 201
    new_card_id = created.json()["id"]
    assert created.json()["title"] == "New task"

    updated = client.patch(
        f"/api/cards/{new_card_id}",
        json={"title": "Updated task", "details": "Updated details."},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Updated task"

    moved = client.patch(
        "/api/cards/card-1/move",
        json={"column_id": "col-review", "position": 1},
    )
    assert moved.status_code == 200
    moved_board = moved.json()
    assert moved_board["columns"][0]["cardIds"] == ["card-2", new_card_id]
    assert moved_board["columns"][0]["title"] == "Ready"
    assert moved_board["columns"][3]["cardIds"] == ["card-6", "card-1"]

    deleted = client.delete(f"/api/cards/{new_card_id}")
    assert deleted.status_code == 204
    assert client.get("/api/board").json()["columns"][0]["cardIds"] == ["card-2"]


def test_card_can_be_reordered_within_its_column(client: TestClient) -> None:
    response = client.patch(
        "/api/cards/card-2/move",
        json={"column_id": "col-backlog", "position": 0},
    )

    assert response.status_code == 200
    assert response.json()["columns"][0]["cardIds"] == ["card-2", "card-1"]


def test_moves_to_empty_column_and_appends_by_default(client: TestClient) -> None:
    for card_id in ("card-7", "card-8"):
        response = client.patch(
            f"/api/cards/{card_id}/move",
            json={"column_id": "col-backlog"},
        )
        assert response.status_code == 200

    response = client.patch(
        "/api/cards/card-1/move",
        json={"column_id": "col-done"},
    )

    assert response.status_code == 200
    board = response.json()
    assert board["columns"][0]["cardIds"] == ["card-2", "card-7", "card-8"]
    assert board["columns"][4]["cardIds"] == ["card-1"]


def test_missing_records_and_invalid_positions_return_errors(client: TestClient) -> None:
    assert client.patch(
        "/api/columns/missing",
        json={"title": "Missing"},
    ).status_code == 404
    assert client.delete("/api/cards/missing").status_code == 404
    assert client.patch(
        "/api/cards/card-1/move",
        json={"column_id": "missing"},
    ).status_code == 404
    assert client.patch(
        "/api/cards/card-1/move",
        json={"column_id": "col-review", "position": 3},
    ).status_code == 422
    assert client.patch(
        "/api/columns/col-backlog",
        json={"title": "   "},
    ).status_code == 422
    assert client.patch(
        "/api/cards/card-1",
        json={},
    ).status_code == 422


def test_database_migration_is_idempotent(database_path: Path) -> None:
    initialize_database(database_path)
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "UPDATE columns SET title = 'Keep this title' WHERE id = 'col-backlog'"
        )

    initialize_database(database_path)

    with sqlite3.connect(database_path) as connection:
        assert connection.execute(
            "SELECT title FROM columns WHERE id = 'col-backlog'"
        ).fetchone()[0] == "Keep this title"
        assert connection.execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 8


def test_frontend_and_existing_api_routes_are_still_served(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert "Kanban Studio" in page.text

    parser = StaticAssetParser()
    parser.feed(page.text)
    assert parser.assets
    assert client.get(parser.assets[0]).status_code == 200
    assert client.get("/api/health").json() == {
        "status": "ok",
        "service": "pm-backend",
    }
    assert client.get("/api/hello").json() == {
        "message": "Hello from the PM backend API",
    }
