import json
import os
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from groq import Groq, GroqError
from dotenv import load_dotenv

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
MODEL = "openai/gpt-oss-120b"
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def _groq_api_key() -> str | None:
    load_dotenv(ENV_FILE)
    return os.getenv("GROQ_API_KEY") or os.getenv("groq_api_key")


def _build_ai_messages(
    request: "AIChatRequest", board: dict
) -> list[dict[str, str]]:
    schema = AIChatResponse.model_json_schema()
    system_prompt = (
        "Vous êtes un assistant de gestion de projet. Répondez à la question et "
        "proposez des modifications au tableau si nécessaire. Utilisez uniquement "
        "les identifiants de colonnes et de cartes existants. Rédigez toujours en "
        "français le message destiné à l’utilisateur ainsi que les nouveaux titres "
        "et détails de cartes. Renvoyez un objet JSON conforme à ce schéma :\n"
        f"{json.dumps(schema, ensure_ascii=False)}\n"
        "Utilisez un tableau updates vide si aucune modification n’est nécessaire."
    )
    messages = [{"role": "system", "content": system_prompt}]
    for history in request.history:
        messages.append({"role": history.role, "content": history.content})
    messages.append(
        {
            "role": "user",
            "content": (
                "Current board JSON:\n"
                f"{json.dumps(board, ensure_ascii=False)}\n\n"
                f"User question: {request.message}"
            ),
        }
    )
    return messages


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


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[str, Field(min_length=1)]


class AIChatRequest(BaseModel):
    message: Annotated[str, Field(min_length=1)]
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)


class RenameColumnUpdate(BaseModel):
    type: Literal["rename_column"]
    column_id: str
    title: Annotated[str, Field(min_length=1)]


class CreateCardUpdate(BaseModel):
    type: Literal["create_card"]
    column_id: str
    title: Annotated[str, Field(min_length=1)]
    details: str = ""


class UpdateCardUpdate(BaseModel):
    type: Literal["update_card"]
    card_id: str
    title: Annotated[str | None, Field(min_length=1)] = None
    details: str | None = None


class MoveCardUpdate(BaseModel):
    type: Literal["move_card"]
    card_id: str
    column_id: str
    position: Annotated[int | None, Field(ge=0)] = None


class DeleteCardUpdate(BaseModel):
    type: Literal["delete_card"]
    card_id: str


AIUpdate = (
    RenameColumnUpdate
    | CreateCardUpdate
    | UpdateCardUpdate
    | MoveCardUpdate
    | DeleteCardUpdate
)


class AIChatResponse(BaseModel):
    message: Annotated[str, Field(min_length=1)]
    updates: list[
        Annotated[AIUpdate, Field(discriminator="type")]
    ]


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

    @application.post("/api/ai/test")
    async def test_ai_connection() -> dict[str, str]:
        api_key = _groq_api_key()
        if not api_key:
            raise HTTPException(
                status_code=503,
                detail="La clé API Groq n’est pas configurée.",
            )
        try:
            response = Groq(api_key=api_key).chat.completions.create(
                model=MODEL,
                messages=[
                    {"role": "user", "content": "Reply with only the answer: 2 + 2"}
                ],
                temperature=0,
            )
            answer = response.choices[0].message.content
        except GroqError as error:
            raise HTTPException(
                status_code=502,
                detail="Groq a renvoyé une erreur ou est injoignable.",
            ) from error
        if not answer:
            raise HTTPException(
                status_code=502,
                detail="Groq a renvoyé une réponse vide.",
            )
        return {"model": MODEL, "answer": answer}

    @application.post("/api/ai/chat")
    async def chat_with_board(request: AIChatRequest) -> dict:
        api_key = _groq_api_key()
        if not api_key:
            raise HTTPException(
                status_code=503,
                detail="La clé API Groq n’est pas configurée.",
            )

        with closing(database()) as connection:
            board = get_board(connection)
        messages = _build_ai_messages(request, board)

        try:
            response = Groq(api_key=api_key).chat.completions.create(
                model=MODEL,
                messages=messages,
                temperature=0,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content
        except GroqError as error:
            raise HTTPException(
                status_code=502,
                detail="Groq a renvoyé une erreur ou est injoignable.",
            ) from error
        if not content:
            raise HTTPException(
                status_code=502,
                detail="Groq a renvoyé une réponse vide.",
            )

        try:
            ai_response = AIChatResponse.model_validate_json(content)
        except Exception as error:
            raise HTTPException(
                status_code=502,
                detail="Groq a renvoyé une réponse structurée invalide.",
            ) from error

        try:
            with closing(database()) as connection, connection:
                for update in ai_response.updates:
                    if isinstance(update, RenameColumnUpdate):
                        title = update.title.strip()
                        if not title:
                            raise ValueError("Le nom de la colonne ne peut pas être vide.")
                        if get_column(connection, update.column_id) is None:
                            raise ValueError("Identifiant de colonne inconnu.")
                        connection.execute(
                            "UPDATE columns SET title = ? WHERE id = ?",
                            (title, update.column_id),
                        )

                    elif isinstance(update, CreateCardUpdate):
                        title = update.title.strip()
                        if not title:
                            raise ValueError("Le titre de la carte ne peut pas être vide.")
                        if get_column(connection, update.column_id) is None:
                            raise ValueError("Identifiant de colonne inconnu.")
                        position = connection.execute(
                            "SELECT COUNT(*) FROM cards WHERE column_id = ?",
                            (update.column_id,),
                        ).fetchone()[0]
                        card_id = f"card-{uuid4().hex}"
                        timestamp = _utc_now()
                        connection.execute(
                            """
                            INSERT INTO cards (
                                id, column_id, title, details, position,
                                created_at, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                card_id,
                                update.column_id,
                                title,
                                update.details,
                                position,
                                timestamp,
                                timestamp,
                            ),
                        )

                    elif isinstance(update, UpdateCardUpdate):
                        if update.title is None and update.details is None:
                            raise ValueError(
                                "La modification doit préciser un titre ou des détails."
                            )
                        card = get_card(connection, update.card_id)
                        if card is None:
                            raise ValueError("Identifiant de carte inconnu.")
                        current = connection.execute(
                            "SELECT title, details FROM cards WHERE id = ?",
                            (update.card_id,),
                        ).fetchone()
                        title = (
                            update.title.strip()
                            if update.title is not None
                            else current["title"]
                        )
                        if not title:
                            raise ValueError("Le titre de la carte ne peut pas être vide.")
                        details = (
                            update.details
                            if update.details is not None
                            else current["details"]
                        )
                        connection.execute(
                            """
                            UPDATE cards
                            SET title = ?, details = ?, updated_at = ?
                            WHERE id = ?
                            """,
                            (title, details, _utc_now(), update.card_id),
                        )

                    elif isinstance(update, MoveCardUpdate):
                        card = get_card(connection, update.card_id)
                        if card is None:
                            raise ValueError("Identifiant de carte inconnu.")
                        if get_column(connection, update.column_id) is None:
                            raise ValueError("Identifiant de colonne inconnu.")

                        source_column_id = card["column_id"]
                        source_ids = [
                            row["id"]
                            for row in connection.execute(
                                "SELECT id FROM cards "
                                "WHERE column_id = ? ORDER BY position",
                                (source_column_id,),
                            )
                        ]
                        source_ids.remove(update.card_id)
                        target_ids = (
                            source_ids
                            if source_column_id == update.column_id
                            else [
                                row["id"]
                                for row in connection.execute(
                                    "SELECT id FROM cards "
                                    "WHERE column_id = ? ORDER BY position",
                                    (update.column_id,),
                                )
                            ]
                        )
                        position = (
                            len(target_ids)
                            if update.position is None
                            else update.position
                        )
                        if position > len(target_ids):
                            raise ValueError("Position de carte invalide.")
                        target_ids.insert(position, update.card_id)
                        if source_column_id != update.column_id:
                            connection.execute(
                                "UPDATE cards SET column_id = ?, position = ? "
                                "WHERE id = ?",
                                (
                                    update.column_id,
                                    -len(target_ids) - 1,
                                    update.card_id,
                                ),
                            )
                            set_card_order(
                                connection, source_column_id, source_ids
                            )
                        set_card_order(connection, update.column_id, target_ids)

                    elif isinstance(update, DeleteCardUpdate):
                        card = get_card(connection, update.card_id)
                        if card is None:
                            raise ValueError("Identifiant de carte inconnu.")
                        column_id = card["column_id"]
                        connection.execute(
                            "DELETE FROM cards WHERE id = ?",
                            (update.card_id,),
                        )
                        remaining_ids = [
                            row["id"]
                            for row in connection.execute(
                                "SELECT id FROM cards "
                                "WHERE column_id = ? ORDER BY position",
                                (column_id,),
                            )
                        ]
                        set_card_order(connection, column_id, remaining_ids)

                if ai_response.updates:
                    touch_board(connection)

                updated_board = get_board(connection)
        except ValueError as error:
            raise HTTPException(
                status_code=422,
                detail=f"Modification de l’assistant refusée : {error}",
            ) from error

        return {
            "message": ai_response.message,
            "updates": [update.model_dump() for update in ai_response.updates],
            "board": updated_board,
        }

    @application.get("/api/board", response_model=BoardModel)
    async def read_board() -> dict:
        with closing(database()) as connection:
            return get_board(connection)

    @application.patch("/api/columns/{column_id}", response_model=ColumnResponse)
    async def rename_column(column_id: str, update: ColumnUpdate) -> dict[str, str]:
        title = update.title.strip()
        if not title:
            raise HTTPException(
                status_code=422,
                detail="Le nom de la colonne ne peut pas être vide.",
            )

        with closing(database()) as connection, connection:
            if get_column(connection, column_id) is None:
                raise HTTPException(status_code=404, detail="Colonne introuvable.")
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
            raise HTTPException(
                status_code=422,
                detail="Le titre de la carte ne peut pas être vide.",
            )

        card_id = f"card-{uuid4().hex}"
        with closing(database()) as connection, connection:
            if get_column(connection, column_id) is None:
                raise HTTPException(status_code=404, detail="Colonne introuvable.")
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
                status_code=422,
                detail="Précisez au moins un champ de la carte.",
            )

        with closing(database()) as connection, connection:
            card = get_card(connection, card_id)
            if card is None:
                raise HTTPException(status_code=404, detail="Carte introuvable.")
            current = connection.execute(
                "SELECT title, details FROM cards WHERE id = ?",
                (card_id,),
            ).fetchone()
            title = update.title.strip() if update.title is not None else current["title"]
            if not title:
                raise HTTPException(
                    status_code=422,
                    detail="Le titre de la carte ne peut pas être vide.",
                )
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
                raise HTTPException(status_code=404, detail="Carte introuvable.")
            if get_column(connection, move.column_id) is None:
                raise HTTPException(
                    status_code=404,
                    detail="Colonne de destination introuvable.",
                )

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
                    detail=(
                        "La position doit se trouver dans la plage de cartes "
                        "de la colonne."
                    ),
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
                raise HTTPException(status_code=404, detail="Carte introuvable.")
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

    @application.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    )
    async def unknown_api_route(path: str) -> None:
        raise HTTPException(
            status_code=404,
            detail="Point d’accès API introuvable.",
        )

    application.mount(
        "/",
        StaticFiles(directory=frontend_dir, html=True, check_dir=False),
        name="frontend",
    )
    return application


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


app = create_app()
