# SQLite database

The approved SQLite schema is in [db_schema.json](./db_schema.json). The backend stores users, one board per user, ordered board columns, and ordered cards. Text IDs preserve compatibility with the frontend's current string identifiers. Renaming a column changes its title without changing its ID; moving a card updates its column and position.

## Database lifecycle

- Create the database file and tables automatically when the backend starts if they do not exist.
- Seed the MVP user `user`, one board, the five initial columns, and the demo cards only when the database is empty. Store a salted password hash, never the `password` plaintext.
- Enable SQLite foreign-key enforcement on every database connection.
- Apply schema changes using numbered SQL migrations tracked with SQLite's `PRAGMA user_version`. Apply each migration in a transaction. The current schema is version 2; version 2 translates unchanged demo board content into French without overwriting user-edited card details or renamed columns.
- Store the database at `/app/backend/data/pm.sqlite3` in the container and mount a named Docker volume at `/app/backend/data`. This preserves user data when the container is rebuilt or replaced.

## Backend and frontend data shape

The backend keeps the normalized relational tables internally and returns the existing frontend shape: ordered columns with `cardIds`, plus a card object keyed by card ID. Positions preserve column and card order. Card create, edit, delete, and move operations, along with column renames, update their rows transactionally. The frontend fetches this shape on sign-in and refreshes it after each mutation.

## Authentication boundary

The current Part 4 login is a client-side MVP gate. It does not authenticate requests to FastAPI and is not a security boundary. For this local-only phase, board endpoints always use the seeded `user` and accept unauthenticated requests. Docker Compose binds the service to `127.0.0.1`; do not expose or forward the API to a network. Before remote access or multi-user use, implement verified server-side sessions and derive the user from the session rather than trusting a browser-supplied user ID.

## Validation

The backend tests use temporary SQLite files and cover automatic database creation, one-time seeding, ordered board reads, column and card mutations, within- and cross-column moves, invalid requests, and static frontend serving.
