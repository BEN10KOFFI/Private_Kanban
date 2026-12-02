import hashlib
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

SCHEMA_VERSION = 2
MVP_USERNAME = "user"
MVP_PASSWORD = "password"

INITIAL_COLUMNS = [
    ("col-backlog", "À faire", ["card-1", "card-2"]),
    ("col-discovery", "Découverte", ["card-3"]),
    ("col-progress", "En cours", ["card-4", "card-5"]),
    ("col-review", "À réviser", ["card-6"]),
    ("col-done", "Terminé", ["card-7", "card-8"]),
]

INITIAL_CARDS = {
    "card-1": (
        "Définir les axes de la feuille de route",
        "Élaborer les priorités trimestrielles avec leurs impacts et indicateurs.",
    ),
    "card-2": (
        "Recueillir les retours clients",
        "Examiner les demandes au support, les notes commerciales et les retours de résiliation.",
    ),
    "card-3": (
        "Prototyper la vue analytique",
        "Esquisser la mise en page initiale du tableau de bord et ses principaux niveaux de détail.",
    ),
    "card-4": (
        "Harmoniser les statuts",
        "Uniformiser les noms des colonnes et le ton du tableau.",
    ),
    "card-5": (
        "Concevoir les cartes",
        "Améliorer la hiérarchie et l’espacement pour parcourir rapidement les listes.",
    ),
    "card-6": (
        "Tester les micro-interactions",
        "Vérifier les états au survol, à la sélection et pendant le chargement.",
    ),
    "card-7": (
        "Publier la page marketing",
        "Texte final approuvé et ressources graphiques livrées.",
    ),
    "card-8": (
        "Clôturer le sprint d’intégration",
        "Rédiger les notes de version et les partager en interne.",
    ),
}


def connect(database_path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(database_path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


def _password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return f"pbkdf2_sha256$310000${salt.hex()}${digest.hex()}"


def initialize_database(database_path: Path) -> None:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(database_path)) as connection, connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {version} is newer than supported "
                f"version {SCHEMA_VERSION}."
            )
        if version == SCHEMA_VERSION:
            return

        if version == 1:
            connection.execute("BEGIN")
            for column_id, old_title, new_title in [
                ("col-backlog", "Backlog", "À faire"),
                ("col-discovery", "Discovery", "Découverte"),
                ("col-progress", "In Progress", "En cours"),
                ("col-review", "Review", "À réviser"),
                ("col-done", "Done", "Terminé"),
            ]:
                connection.execute(
                    "UPDATE columns SET title = ? WHERE id = ? AND title = ?",
                    (new_title, column_id, old_title),
                )

            old_cards = {
                "card-1": (
                    "Align roadmap themes",
                    "Draft quarterly themes with impact statements and metrics.",
                ),
                "card-2": (
                    "Gather customer signals",
                    "Review support tags, sales notes, and churn feedback.",
                ),
                "card-3": (
                    "Prototype analytics view",
                    "Sketch initial dashboard layout and key drill-downs.",
                ),
                "card-4": (
                    "Refine status language",
                    "Standardize column labels and tone across the board.",
                ),
                "card-5": (
                    "Design card layout",
                    "Add hierarchy and spacing for scanning dense lists.",
                ),
                "card-6": (
                    "QA micro-interactions",
                    "Verify hover, focus, and loading states.",
                ),
                "card-7": (
                    "Ship marketing page",
                    "Final copy approved and asset pack delivered.",
                ),
                "card-8": (
                    "Close onboarding sprint",
                    "Document release notes and share internally.",
                ),
            }
            timestamp = datetime.now(timezone.utc).isoformat()
            for card_id, (old_title, old_details) in old_cards.items():
                new_title, new_details = INITIAL_CARDS[card_id]
                connection.execute(
                    """
                    UPDATE cards
                    SET title = ?,
                        details = CASE WHEN details = ? THEN ? ELSE details END,
                        updated_at = ?
                    WHERE id = ? AND title = ?
                    """,
                    (
                        new_title,
                        old_details,
                        new_details,
                        timestamp,
                        card_id,
                        old_title,
                    ),
                )
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            return

        connection.execute("BEGIN")
        connection.execute(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE boards (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE columns (
                id TEXT PRIMARY KEY,
                board_id TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                position INTEGER NOT NULL,
                UNIQUE(board_id, position)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE cards (
                id TEXT PRIMARY KEY,
                column_id TEXT NOT NULL REFERENCES columns(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                position INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(column_id, position)
            )
            """
        )
        connection.execute("CREATE INDEX idx_columns_board ON columns(board_id)")
        connection.execute("CREATE INDEX idx_cards_column ON cards(column_id)")

        timestamp = datetime.now(timezone.utc).isoformat()
        user_id = str(uuid4())
        board_id = str(uuid4())
        connection.execute(
            """
            INSERT INTO users (id, username, password_hash, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, MVP_USERNAME, _password_hash(MVP_PASSWORD), timestamp),
        )
        connection.execute(
            """
            INSERT INTO boards (id, user_id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (board_id, user_id, "Studio Kanban", timestamp, timestamp),
        )
        for column_position, (column_id, title, card_ids) in enumerate(
            INITIAL_COLUMNS
        ):
            connection.execute(
                """
                INSERT INTO columns (id, board_id, title, position)
                VALUES (?, ?, ?, ?)
                """,
                (column_id, board_id, title, column_position),
            )
            for card_position, card_id in enumerate(card_ids):
                card_title, details = INITIAL_CARDS[card_id]
                connection.execute(
                    """
                    INSERT INTO cards (
                        id, column_id, title, details, position, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        card_id,
                        column_id,
                        card_title,
                        details,
                        card_position,
                        timestamp,
                        timestamp,
                    ),
                )
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def get_board(connection: sqlite3.Connection) -> dict[str, Any]:
    board = connection.execute(
        """
        SELECT boards.id
        FROM boards
        JOIN users ON users.id = boards.user_id
        WHERE users.username = ?
        """,
        (MVP_USERNAME,),
    ).fetchone()
    if board is None:
        raise RuntimeError("The MVP user's board has not been initialized.")

    column_rows = connection.execute(
        """
        SELECT id, title
        FROM columns
        WHERE board_id = ?
        ORDER BY position
        """,
        (board["id"],),
    ).fetchall()
    columns = []
    cards: dict[str, dict[str, str]] = {}
    for column in column_rows:
        card_rows = connection.execute(
            """
            SELECT id, title, details
            FROM cards
            WHERE column_id = ?
            ORDER BY position
            """,
            (column["id"],),
        ).fetchall()
        card_ids = [card["id"] for card in card_rows]
        columns.append(
            {"id": column["id"], "title": column["title"], "cardIds": card_ids}
        )
        cards.update(
            {
                card["id"]: {
                    "id": card["id"],
                    "title": card["title"],
                    "details": card["details"],
                }
                for card in card_rows
            }
        )
    return {"columns": columns, "cards": cards}


def get_column(connection: sqlite3.Connection, column_id: str) -> sqlite3.Row | None:
    return connection.execute(
        """
        SELECT columns.id
        FROM columns
        JOIN boards ON boards.id = columns.board_id
        JOIN users ON users.id = boards.user_id
        WHERE columns.id = ? AND users.username = ?
        """,
        (column_id, MVP_USERNAME),
    ).fetchone()


def get_card(
    connection: sqlite3.Connection, card_id: str
) -> sqlite3.Row | None:
    return connection.execute(
        """
        SELECT cards.id, cards.column_id
        FROM cards
        JOIN columns ON columns.id = cards.column_id
        JOIN boards ON boards.id = columns.board_id
        JOIN users ON users.id = boards.user_id
        WHERE cards.id = ? AND users.username = ?
        """,
        (card_id, MVP_USERNAME),
    ).fetchone()


def touch_board(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        UPDATE boards
        SET updated_at = ?
        WHERE user_id = (SELECT id FROM users WHERE username = ?)
        """,
        (datetime.now(timezone.utc).isoformat(), MVP_USERNAME),
    )


def set_card_order(
    connection: sqlite3.Connection, column_id: str, card_ids: list[str]
) -> None:
    connection.executemany(
        "UPDATE cards SET position = ? WHERE id = ? AND column_id = ?",
        [
            (-index - 1, card_id, column_id)
            for index, card_id in enumerate(card_ids)
        ],
    )
    connection.executemany(
        "UPDATE cards SET position = ? WHERE id = ? AND column_id = ?",
        [(index, card_id, column_id) for index, card_id in enumerate(card_ids)],
    )
