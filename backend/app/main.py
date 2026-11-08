import os
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.database import (
    connect,
    get_board,
    get_card,
    get_column,
    initialize_database,
    set_card_order,
    touch_board,
)

DEFAULT_STATIC_DIR = Path(__file__).parent / "static"
DEFAULT_DATABASE_PATH = Path(__file__).parent.parent / "data" / "pm.sqlite3"


class CardModel(BaseModel):
    id: str
    title: str
    details: str


class ColumnModel(BaseModel):
    id: str
    title: str
    cardIds: list[str]


class BoardModel(BaseModel):
    columns: list[ColumnModel]
    cards: dict[str, CardModel]


class ColumnUpdate(BaseModel):
    title: Annotated[str, Field(min_length=1)]


class CardCreate(BaseModel):
    title: Annotated[str, Field(min_length=1)]
    details: str = ""


class CardUpdate(BaseModel):
    title: Annotated[str | None, Field(min_length=1)] = None
    details: str | None = None


class CardMove(BaseModel):
    column_id: str
    position: Annotated[int | None, Field(ge=0)] = None


class CardResponse(BaseModel):
    id: str
    title: str
    details: str


class ColumnResponse(BaseModel):
    id: str
    title: str


def create_app(
    static_dir: Path | None = None,
    database_path: Path | None = None,
) -> FastAPI:
    frontend_dir = static_dir or Path(os.getenv("PM_STATIC_DIR", DEFAULT_STATIC_DIR))

    db_path = database_path or Path(
        os.getenv("PM_DATABASE_PATH", DEFAULT_DATABASE_PATH)
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if not frontend_dir.is_dir():
            raise RuntimeError(
                f"Frontend static directory does not exist: {frontend_dir}"
            )
        initialize_database(db_path)
        yield

    application = FastAPI(title="PM Backend", version="0.1.0", lifespan=lifespan)

    def database() -> sqlite3.Connection:
        return connect(db_path)

    @application.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "pm-backend"}

    @application.get("/api/hello")
    async def hello() -> dict[str, str]:
        return {"message": "Hello from the PM backend API"}

    @application.get("/api/board", response_model=BoardModel)
    async def read_board() -> dict:
        with closing(database()) as connection:
            return get_board(connection)

    @application.patch("/api/columns/{column_id}", response_model=ColumnResponse)
    async def rename_column(column_id: str, update: ColumnUpdate) -> dict[str, str]:
        title = update.title.strip()
        if not title:
            raise HTTPException(status_code=422, detail="Column title cannot be empty.")

        with closing(database()) as connection, connection:
            if get_column(connection, column_id) is None:
                raise HTTPException(status_code=404, detail="Column not found.")
            connection.execute(
                "UPDATE columns SET title = ? WHERE id = ?",
                (title, column_id),
            )
            touch_board(connection)
        return {"id": column_id, "title": title}

    @application.post(
        "/api/columns/{column_id}/cards",
        response_model=CardResponse,
        status_code=201,
    )
    async def create_card(column_id: str, card: CardCreate) -> dict[str, str]:
        title = card.title.strip()
        if not title:
            raise HTTPException(status_code=422, detail="Card title cannot be empty.")

        card_id = f"card-{uuid4().hex}"
        with closing(database()) as connection, connection:
            if get_column(connection, column_id) is None:
                raise HTTPException(status_code=404, detail="Column not found.")
            position = connection.execute(
                "SELECT COUNT(*) FROM cards WHERE column_id = ?",
                (column_id,),
            ).fetchone()[0]
            timestamp = _utc_now()
            connection.execute(
                """
                INSERT INTO cards (
                    id, column_id, title, details, position, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    card_id,
                    column_id,
                    title,
                    card.details,
                    position,
                    timestamp,
                    timestamp,
                ),
            )
            touch_board(connection)
        return {"id": card_id, "title": title, "details": card.details}

    @application.patch("/api/cards/{card_id}", response_model=CardResponse)
    async def update_card(card_id: str, update: CardUpdate) -> dict[str, str]:
        if update.title is None and update.details is None:
            raise HTTPException(
                status_code=422, detail="At least one card field must be provided."
            )

        with closing(database()) as connection, connection:
            card = get_card(connection, card_id)
            if card is None:
                raise HTTPException(status_code=404, detail="Card not found.")
            current = connection.execute(
                "SELECT title, details FROM cards WHERE id = ?",
                (card_id,),
            ).fetchone()
            title = update.title.strip() if update.title is not None else current["title"]
            if not title:
                raise HTTPException(status_code=422, detail="Card title cannot be empty.")
            details = update.details if update.details is not None else current["details"]
            connection.execute(
                "UPDATE cards SET title = ?, details = ?, updated_at = ? WHERE id = ?",
                (title, details, _utc_now(), card_id),
            )
            touch_board(connection)
        return {"id": card_id, "title": title, "details": details}

    @application.patch("/api/cards/{card_id}/move", response_model=BoardModel)
    async def move_card(card_id: str, move: CardMove) -> dict:
        with closing(database()) as connection, connection:
            card = get_card(connection, card_id)
            if card is None:
                raise HTTPException(status_code=404, detail="Card not found.")
            if get_column(connection, move.column_id) is None:
                raise HTTPException(status_code=404, detail="Target column not found.")

            source_column_id = card["column_id"]
            source_ids = [
                row["id"]
                for row in connection.execute(
                    "SELECT id FROM cards WHERE column_id = ? ORDER BY position",
                    (source_column_id,),
                )
            ]
            source_ids.remove(card_id)
            target_ids = (
                source_ids
                if source_column_id == move.column_id
                else [
                    row["id"]
                    for row in connection.execute(
                        "SELECT id FROM cards WHERE column_id = ? ORDER BY position",
                        (move.column_id,),
                    )
                ]
            )
            position = len(target_ids) if move.position is None else move.position
            if position > len(target_ids):
                raise HTTPException(
                    status_code=422,
                    detail="Position must be within the target column's card range.",
                )
            target_ids.insert(position, card_id)

            if source_column_id != move.column_id:
                connection.execute(
                    "UPDATE cards SET column_id = ?, position = ? WHERE id = ?",
                    (move.column_id, -len(target_ids) - 1, card_id),
                )
                set_card_order(connection, source_column_id, source_ids)
            set_card_order(connection, move.column_id, target_ids)
            connection.execute(
                "UPDATE cards SET updated_at = ? WHERE id = ?",
                (_utc_now(), card_id),
            )
            touch_board(connection)
        with closing(database()) as connection:
            return get_board(connection)

    @application.delete("/api/cards/{card_id}", status_code=204)
    async def delete_card(card_id: str) -> Response:
        with closing(database()) as connection, connection:
            card = get_card(connection, card_id)
            if card is None:
                raise HTTPException(status_code=404, detail="Card not found.")
            column_id = card["column_id"]
            connection.execute("DELETE FROM cards WHERE id = ?", (card_id,))
            remaining_ids = [
                row["id"]
                for row in connection.execute(
                    "SELECT id FROM cards WHERE column_id = ? ORDER BY position",
                    (column_id,),
                )
            ]
            set_card_order(connection, column_id, remaining_ids)
            touch_board(connection)
        return Response(status_code=204)

    application.mount(
        "/",
        StaticFiles(directory=frontend_dir, html=True, check_dir=False),
        name="frontend",
    )
    return application


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


app = create_app()
