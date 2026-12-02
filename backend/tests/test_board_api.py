import sqlite3
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from groq import GroqError

from app.database import initialize_database
from app.main import AIChatRequest, _build_ai_messages, create_app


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
    assert [column["title"] for column in board["columns"]] == [
        "À faire",
        "Découverte",
        "En cours",
        "À réviser",
        "Terminé",
    ]
    assert board["columns"][0]["cardIds"] == ["card-1", "card-2"]
    assert len(board["cards"]) == 8

    with sqlite3.connect(database_path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 2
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


def test_french_migration_translates_only_default_board_content(
    database_path: Path,
) -> None:
    initialize_database(database_path)
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "UPDATE columns SET title = 'Backlog' WHERE id = 'col-backlog'"
        )
        connection.execute(
            """
            UPDATE cards
            SET title = 'Align roadmap themes',
                details = 'Draft quarterly themes with impact statements and metrics.'
            WHERE id = 'card-1'
            """
        )
        connection.execute(
            """
            UPDATE cards
            SET title = 'Gather customer signals',
                details = 'Mes notes personnalisées'
            WHERE id = 'card-2'
            """
        )
        connection.execute("PRAGMA user_version = 1")

    initialize_database(database_path)

    with sqlite3.connect(database_path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 2
        assert connection.execute(
            "SELECT title FROM columns WHERE id = 'col-backlog'"
        ).fetchone()[0] == "À faire"
        assert connection.execute(
            "SELECT title, details FROM cards WHERE id = 'card-1'"
        ).fetchone() == (
            "Définir les axes de la feuille de route",
            "Élaborer les priorités trimestrielles avec leurs impacts et indicateurs.",
        )
        assert connection.execute(
            "SELECT title, details FROM cards WHERE id = 'card-2'"
        ).fetchone() == (
            "Recueillir les retours clients",
            "Mes notes personnalisées",
        )


def test_frontend_and_existing_api_routes_are_still_served(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert "Studio Kanban" in page.text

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
    missing_api = client.get("/api/not-a-route")
    assert missing_api.status_code == 404
    assert missing_api.headers["content-type"].startswith("application/json")
    assert missing_api.json() == {
        "detail": "Point d’accès API introuvable."
    }


def test_ai_connection_returns_groq_answer(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.main._groq_api_key", lambda: "test-key")

    class FakeGroq:
        def __init__(self, api_key: str) -> None:
            assert api_key == "test-key"
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs: object) -> SimpleNamespace:
            assert kwargs["model"] == "openai/gpt-oss-120b"
            assert kwargs["messages"] == [
                {"role": "user", "content": "Reply with only the answer: 2 + 2"}
            ]
            assert kwargs["temperature"] == 0
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="4"),
                    )
                ]
            )

    monkeypatch.setattr("app.main.Groq", FakeGroq)

    response = client.post("/api/ai/test")

    assert response.status_code == 200
    assert response.json() == {
        "model": "openai/gpt-oss-120b",
        "answer": "4",
    }


def test_ai_connection_requires_configured_key(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.main._groq_api_key", lambda: None)

    response = client.post("/api/ai/test")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "La clé API Groq n’est pas configurée."
    }


def test_ai_connection_handles_groq_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.main._groq_api_key", lambda: "test-key")

    class FakeGroq:
        def __init__(self, api_key: str) -> None:
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **_: object) -> None:
            raise GroqError("provider unavailable")

    monkeypatch.setattr("app.main.Groq", FakeGroq)

    response = client.post("/api/ai/test")

    assert response.status_code == 502
    assert response.json() == {
        "detail": "Groq a renvoyé une erreur ou est injoignable."
    }


def test_ai_payload_contains_board_history_and_question() -> None:
    board = client_board = {
        "columns": [{"id": "col-backlog", "title": "Backlog", "cardIds": []}],
        "cards": {},
    }
    request = AIChatRequest(
        message="Create a task",
        history=[{"role": "user", "content": "Show me the backlog"}],
    )

    messages = _build_ai_messages(request, board)

    assert "Current board JSON:" in messages[-1]["content"]
    assert '"col-backlog"' in messages[-1]["content"]
    assert "Create a task" in messages[-1]["content"]
    assert messages[1] == {
        "role": "user",
        "content": "Show me the backlog",
    }
    assert "en français" in messages[0]["content"]
    assert client_board == board


def test_ai_chat_answers_without_board_updates(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.main._groq_api_key", lambda: "test-key")

    class FakeGroq:
        def __init__(self, api_key: str) -> None:
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **_: object) -> SimpleNamespace:
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content='{"message":"There are five columns.","updates":[]}'
                        )
                    )
                ]
            )

    monkeypatch.setattr("app.main.Groq", FakeGroq)

    response = client.post(
        "/api/ai/chat",
        json={"message": "How many columns are there?", "history": []},
    )

    assert response.status_code == 200
    assert response.json()["message"] == "There are five columns."
    assert response.json()["updates"] == []
    assert len(response.json()["board"]["columns"]) == 5


def test_ai_chat_applies_valid_board_updates(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.main._groq_api_key", lambda: "test-key")

    class FakeGroq:
        def __init__(self, api_key: str) -> None:
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **_: object) -> SimpleNamespace:
            content = (
                '{"message":"Updated the board.","updates":[{"type":"rename_column",'
                '"column_id":"col-backlog","title":"Ready"},{"type":"create_card",'
                '"column_id":"col-backlog","title":"AI task","details":"Created by AI"},'
                '{"type":"move_card","card_id":"card-1","column_id":"col-review",'
                '"position":1}]}'
            )
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=content)
                    )
                ]
            )

    monkeypatch.setattr("app.main.Groq", FakeGroq)

    response = client.post(
        "/api/ai/chat",
        json={"message": "Rename backlog and move a card"},
    )

    assert response.status_code == 200
    board = response.json()["board"]
    backlog = next(
        column for column in board["columns"] if column["id"] == "col-backlog"
    )
    review = next(
        column for column in board["columns"] if column["id"] == "col-review"
    )
    assert backlog["title"] == "Ready"
    assert "card-1" not in backlog["cardIds"]
    assert "card-1" in review["cardIds"]
    assert any(
        card["title"] == "AI task"
        for card in board["cards"].values()
    )

    restore = client.patch(
        "/api/columns/col-backlog",
        json={"title": "Backlog"},
    )
    assert restore.status_code == 200
    ai_card = next(
        (card_id for card_id, card in board["cards"].items()
         if card["title"] == "AI task"),
        None,
    )
    if ai_card:
        assert client.delete(f"/api/cards/{ai_card}").status_code == 204
    assert client.patch(
        "/api/cards/card-1/move",
        json={"column_id": "col-backlog", "position": 0},
    ).status_code == 200


def test_ai_chat_rejects_malformed_output(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.main._groq_api_key", lambda: "test-key")

    class FakeGroq:
        def __init__(self, api_key: str) -> None:
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **_: object) -> SimpleNamespace:
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content='{"message":"Missing updates"}')
                    )
                ]
            )

    monkeypatch.setattr("app.main.Groq", FakeGroq)

    response = client.post("/api/ai/chat", json={"message": "Do something"})

    assert response.status_code == 502
    assert response.json() == {
        "detail": "Groq a renvoyé une réponse structurée invalide."
    }


def test_ai_chat_rejects_unknown_update_and_preserves_board(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.main._groq_api_key", lambda: "test-key")

    class FakeGroq:
        def __init__(self, api_key: str) -> None:
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **_: object) -> SimpleNamespace:
            content = (
                '{"message":"Invalid request.","updates":[{"type":"rename_column",'
                '"column_id":"missing","title":"Changed"}]}'
            )
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=content)
                    )
                ]
            )

    monkeypatch.setattr("app.main.Groq", FakeGroq)
    before = client.get("/api/board").json()

    response = client.post("/api/ai/chat", json={"message": "Rename missing"})

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Modification de l’assistant refusée : Identifiant de colonne inconnu."
    )
    assert client.get("/api/board").json() == before
