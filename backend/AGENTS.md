# Backend agent guide

This directory contains the FastAPI backend for the project management MVP. It serves the statically exported Next.js frontend and exposes the backend API.

## Current state

The backend is set up to do the following:
- serve the frontend export at `/` and its assets under `/_next/static/`
- expose a health check endpoint at `/api/health`
- expose a simple API response at `/api/hello`
- run locally in a containerized environment as part of the project stack

## Key files

- `app/main.py`: FastAPI application entry point
- `app/database.py`: SQLite initialization, seed data, and board queries
- `pyproject.toml`: Python dependency metadata for the backend
- `app/__init__.py`: package marker
- `tests/test_board_api.py`: API, persistence, and static-serving integration tests

## Groq configuration

Set `groq_api_key` in the repository-root `.env` file or set `GROQ_API_KEY`
in the backend environment. Docker Compose loads the root `.env` automatically.
The model is `openai/gpt-oss-120b`.

The `POST /api/ai/test` route sends a trivial `2 + 2` prompt and reports the
model answer. It returns `503` when no key is configured and `502` when Groq
cannot be reached or returns an error.

## Structured board assistance

`POST /api/ai/chat` accepts `{ "message": "...", "history": [...] }`.
The backend includes the current board, request history, and a Pydantic-derived
JSON schema in the Groq prompt. The response requires `message` and `updates`.
Supported updates are column rename, card create, card edit, card move, and
card delete. All updates run in one transaction and invalid IDs or positions
return `422` without partially changing the board.

## Runtime expectations

- Python 3.12+
- FastAPI
- Uvicorn
- Static frontend assets must be built into `app/static` for the Docker image. Set `PM_STATIC_DIR` when running the backend outside Docker.
- SQLite is stored at `backend/data/pm.sqlite3` by default. Set `PM_DATABASE_PATH` to override it.
- The Docker Compose service publishes only on localhost. Board API endpoints are unauthenticated and must not be exposed outside this local-only MVP.

## Local validation

Build the static frontend first with `npm run build` in `frontend/`. Then run the backend from `backend/` with `PM_STATIC_DIR` set to `../frontend/out`:

```bash
PM_STATIC_DIR=../frontend/out python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

In PowerShell, set the variable before starting Uvicorn:

```powershell
$env:PM_STATIC_DIR = "..\frontend\out"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Then verify:
- `http://localhost:8000/` renders the Kanban board
- `http://localhost:8000/api/board` returns the persisted board
- `http://localhost:8000/api/health` returns JSON
- `http://localhost:8000/api/hello` returns a message from the API

Install the optional test dependencies with `uv pip install --system -e '.[test]'` and run `python -m pytest` from this directory to test backend serving, API mutations, and database behavior.