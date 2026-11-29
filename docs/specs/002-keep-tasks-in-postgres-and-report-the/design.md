# Design — 002 Keep tasks in Postgres and report the database in readiness

## Decisions

- Driver: `psycopg[binary]>=3.2` (psycopg 3, sync API). The handlers are already sync and run in FastAPI's thread pool; the binary extra bundles libpq, so the skeleton Dockerfile (python:3.12-slim, no apt packages) needs no change. No ORM: two statements and one DDL do not justify SQLAlchemy. ADR to create (see report): "Tasks are stored in Postgres through psycopg 3 with one short-lived connection per request".
- One connection per request, no pool: `psycopg.connect(DATABASE_URL, connect_timeout=2, options="-c statement_timeout=5000")`, closed at the end of the request. A pool (psycopg_pool) reconnects with exponential backoff in the background, which can push recovery past the 30 seconds of AC-002.5; a fresh connection per request recovers at the very next request with no state to repair (AC-002.3, AC-002.5). Load is a handful of requests per minute from one web server, so connection cost does not matter at this scale.
- `DATABASE_URL` is read from the environment at every connection attempt, not once at import. An unset or empty value counts as "database unreachable" (`503` on `/tasks`, `503` on `/ready`), never as a start-up error, so the process always starts and `/health` answers (AC-002.4). The PG* variables are not read: `DATABASE_URL` carries all of them.
- The table is created by the store, idempotently, on its first successful connection: `ensure_schema` runs `pg_advisory_xact_lock` + `CREATE TABLE IF NOT EXISTS` in the same transaction as the first `add`/`list` of a store instance, after which the instance remembers it (follows the note "created by the service itself ... never as a startup step"). The advisory lock stops two instances racing on `CREATE TABLE IF NOT EXISTS`, which can otherwise fail with a unique violation on `pg_type` (AC-002.2).
- Creation order comes from `seq BIGINT GENERATED ALWAYS AS IDENTITY` and `ORDER BY seq`; `id` stays `str(uuid.uuid4())` generated in Python and stored as `UUID` (follows the note "server-side sequence column, not the uuid id") (AC-002.1, AC-002.2, AC-002.6).
- `due_date` is stored as `DATE` and returned as `date.isoformat()`, which equals the validated `YYYY-MM-DD` string as sent. `title` is `TEXT`, unchanged.
- Departs from note "Request/response shapes and validation of the Task API's spec 001 stay unchanged": a `title` containing U+0000 is now rejected with `422` (`loc` `["body", "title"]`, `type` `value_error`), because Postgres `TEXT` cannot store NUL and the alternative is a `500`. Every other input validates exactly as in spec 001.
- Database failures map to one exception, `TaskStoreUnavailable`, raised for `psycopg.OperationalError` and `psycopg.InterfaceError` (connect refused, timeout, DNS failure, statement timeout, dropped connection) and for a missing `DATABASE_URL`. An app-level exception handler turns it into `503 {"detail": "The task store is unavailable."}`. Other psycopg errors (programming errors) stay `500`, so bugs are not hidden as outages. The handler logs `task_store_unavailable` with `error=<exception class name>` only, never the URL (it contains the password).
- `/ready` opens its own connection with `connect_timeout=2` and `statement_timeout=2000` and runs `SELECT 1`; any failure is `503 {"status": "not ready"}`. Nothing is cached between calls (AC-002.4, AC-002.5). `/health` does not touch the database.
- `main.py` gains an app factory `create_app() -> FastAPI`; `app = create_app()` stays the uvicorn target. Each call builds an independent instance with its own `TaskStore` in `app.state.task_store`, which is how tests model "two instances" and "a restart" in one process (AC-002.1, AC-002.2).
- Tests run against a real Postgres: devbox gets the package `postgresql@16`, and a session fixture starts a throwaway cluster (`initdb` + `pg_ctl`) on a free localhost port. No Docker, so it runs the same on a laptop and on GitHub-hosted and self-hosted runners. A fixture that cannot find `pg_ctl` fails (never skips), because a skipped persistence test would pass the gate without testing anything.
- No gitops task: the spec's "Provided by the system" states the system plan wires `uses: postgres` (DATABASE_URL, PG*) for this component, and the port and probe paths do not change.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard29_api/db.py` | `database_url()`, `connect(statement_timeout_ms)` context manager, `ping() -> bool`, `TaskStoreUnavailable` | new (t1) |
| `src/taskboard29_api/tasks.py` | models unchanged except the NUL check; `TaskStore` becomes Postgres-backed (`add`, `list`, schema on first use); `get_task_store(request)` reads `request.app.state.task_store`; routes unchanged | changed (t2) |
| `src/taskboard29_api/main.py` | `create_app()` factory; `TaskStoreUnavailable` → `503` handler; `/ready` calls `db.ping()` | changed (t2) |
| `tests/conftest.py` | Postgres fixtures, per-test `DATABASE_URL` and table reset (t1); `client` on a fresh `create_app()`, in-memory reset removed (t2) | changed |
| `tests/test_db_unit.py` | unit tests of `db.py` | new (t1) |
| `tests/test_tasks_unit.py` | unit tests rewritten for the Postgres store | changed (t2) |
| `pyproject.toml`, `uv.lock` | `psycopg[binary]>=3.2` | changed (t1) |
| `devbox.json` | package `postgresql@16` (packages only, no recipe changes) | changed (t1) |
| `docs/env-vars.md` | `DATABASE_URL` | changed (t1) |

## Contract

Unchanged from spec 001 and the system contract; restated where a caller sees it. All bodies are `application/json`.

### `POST /tasks`

Request: `{"title": string, "due_date": "YYYY-MM-DD" | null}` with the spec 001 rules (title 1 to 200 code points, not whitespace-only, not trimmed; due_date optional, a real date in exactly that form; other fields ignored). New: a title containing U+0000 is `422` `value_error` on `["body", "title"]`.

- `201` `{"id": "<uuid4 string>", "title": "<as sent>", "due_date": "YYYY-MM-DD" | null}`, committed before the response is sent (AC-002.6).
- `422` FastAPI validation body `{"detail": [{"type", "loc", "msg", "input"}]}`; title missing / `""` / 201 characters give `type` `missing` / `string_too_short` / `string_too_long` with `loc` `["body", "title"]` and a non-empty `msg`; nothing stored; the database is not contacted (AC-002.7).
- `503` `{"detail": "The task store is unavailable."}` when the database cannot be reached; nothing stored; answered within 10 seconds (AC-002.3).

### `GET /tasks`

- `200` JSON array of every stored task across all instances, `ORDER BY seq` (oldest first), each exactly `{"id", "title", "due_date"}`; `[]` when the table is empty or did not exist yet (it is created on this first connection) (AC-002.1, AC-002.2, AC-002.6).
- `503` `{"detail": "The task store is unavailable."}` (AC-002.3).

### Probes

- `GET /health`: `200` `{"status": "ok"}` always (AC-002.4).
- `GET /ready`: `200` `{"status": "ready"}` when `SELECT 1` succeeds (connect timeout 2 s, statement timeout 2 s); otherwise `503` `{"status": "not ready"}`. Checked on every call, never cached (AC-002.4, AC-002.5).

### Python interfaces (binding for t1/t2 and for tests)

```python
# db.py
class TaskStoreUnavailable(Exception): ...
def database_url() -> str | None   # os.environ.get("DATABASE_URL") or None (empty counts as unset)

@contextmanager
def connect(statement_timeout_ms: int = 5000) -> Iterator[psycopg.Connection[tuple[Any, ...]]]
    # connect_timeout=2 passed as keyword (overrides the URL); options="-c statement_timeout=<ms>"
    # raises TaskStoreUnavailable when the URL is missing, and re-raises psycopg.OperationalError /
    # psycopg.InterfaceError from connecting OR from inside the with-block as TaskStoreUnavailable;
    # closes the connection on exit; other exceptions pass through unchanged

def ping() -> bool                 # with connect(2000): SELECT 1 -> True; any failure -> False; never raises

# tasks.py
class TaskStore:
    def add(self, data: TaskCreate) -> Task         # one transaction: schema (first time) + INSERT, committed
    def list(self) -> list[Task]                    # schema (first time) + SELECT ... ORDER BY seq
def get_task_store(request: Request) -> TaskStore   # request.app.state.task_store

# main.py
def create_app() -> FastAPI
app: FastAPI = create_app()
```

`TaskStore.add` pseudocode:

```
with db.connect() as conn, conn.transaction():
    if not self._schema_ready: ensure_schema(conn)
    conn.execute("INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s)", (id, title, date | None))
self._schema_ready = True
return Task(id=id, title=title, due_date=due_date)
```

### Test hooks (for the testers)

- `tests/conftest.py` provides:
  - `postgres_url` (session): URL of a throwaway Postgres. Uses `TEST_DATABASE_URL` when set; otherwise starts a cluster with `initdb`/`pg_ctl` from devbox on a free `127.0.0.1` port (unix sockets off) and stops it at session end. Fails with "Postgres binaries not found: run the tests with devbox run test" when `pg_ctl` is missing.
  - autouse `_database` (function): `monkeypatch.setenv("DATABASE_URL", postgres_url)` and `TRUNCATE tasks RESTART IDENTITY` when the table exists, so every test starts with an empty database. The table is kept, not dropped.
  - `UNREACHABLE_DATABASE_URL = "postgresql://postgres@127.0.0.1:1/postgres"` (module constant) and fixture `db_down` that sets `DATABASE_URL` to it for the test; `monkeypatch.setenv("DATABASE_URL", postgres_url)` afterwards models "the database is back".
  - `client`: `TestClient(create_app())`, a fresh instance per test (from t2).
- "Restart" (AC-002.1) = a new `TestClient(create_app())` in the same test; "two instances" (AC-002.2) = two `create_app()` clients side by side. "While the service starts" (AC-002.4) = use `db_down`, then `create_app()` and call `/ready` and `/health`.
- The 10-second bound of AC-002.3 can also be exercised with a non-routable host (`postgresql://postgres@10.255.255.1:5432/postgres`): connect fails after 2 s.
- Smoke: the existing `/tasks` smoke tests stay; add a read-only `/ready` smoke check (`200` `{"status": "ready"}`), since a deployed instance has its database.

## Data

Table `tasks`, created by the store on first use under `SELECT pg_advisory_xact_lock(2900020001)`:

```sql
CREATE TABLE IF NOT EXISTS tasks (
    seq        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         UUID        NOT NULL UNIQUE,
    title      TEXT        NOT NULL,
    due_date   DATE        NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

No migration tool: this is the first and only schema version. A later schema change gets its own spec and picks a migration approach then.

## Operations

- New env: `DATABASE_URL` (`postgresql://` URI), supplied by the gitops entry's `uses: postgres`. Unset means every `/tasks` call answers `503` and `/ready` answers `503`.
- Logs (structlog, warning level for failures): `task_created` (task_id), `task_store_unavailable` (error class), `ready_check_failed` (error class). Never the URL, never the title.
- Port, probe paths and the Dockerfile are unchanged.
