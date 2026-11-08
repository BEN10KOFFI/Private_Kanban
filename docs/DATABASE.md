# SQLite database proposal

The proposed SQLite schema is in [db_schema.json](./db_schema.json). It stores users, one board per user, ordered board columns, and ordered cards. Text IDs preserve compatibility with the frontend's current string identifiers. Renaming a column changes its title without changing its ID; moving a card updates its column and position.

## Database lifecycle

- Create the database file and tables automatically when the backend starts if they do not exist.
- Seed the MVP user `user`, one board, the five initial columns, and the demo cards only when the database is empty. Store a salted password hash, never the `password` plaintext.
- Enable SQLite foreign-key enforcement on every database connection.
- Apply schema changes using numbered SQL migrations tracked with SQLite's `PRAGMA user_version`. Apply each migration in a transaction.
- Store the database at `/app/backend/data/pm.sqlite3` in the container and mount a named Docker volume at `/app/backend/data`. This preserves user data when the container is rebuilt or replaced.

## Backend and frontend data shape

The backend can keep the normalized relational tables internally and return the existing frontend shape: ordered columns with `cardIds`, plus a card object keyed by card ID. Positions preserve column and card order. Card create, delete, move, and column rename should update their rows transactionally.

## Authentication boundary

The current Part 4 login is a client-side MVP gate. It does not authenticate requests to FastAPI and is not a security boundary. The `users` table supports real users, but any backend API that selects or modifies a user's board must derive that user from a verified server-side session, not trust a user ID supplied by the browser. The authentication handoff must be settled before exposing user-scoped board APIs.

## Review checkpoint

This is a proposal for user approval before database implementation. In particular, review the table relationships, hashed password field, SQLite file location and Docker volume, and migration approach.
