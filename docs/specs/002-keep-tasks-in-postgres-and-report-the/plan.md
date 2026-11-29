---
spec_id: 002-keep-tasks-in-postgres-and-report-the
shape: service-python
spec_hash: 04a659250400
summary: Postgres-backed task store via psycopg 3, 503 when the database is unreachable, /ready checks SELECT 1
tasks:
  - id: t1
    title: Add the Postgres connection layer and a throwaway test database
    files: [pyproject.toml, uv.lock, devbox.json, src/taskboard29_api/db.py, tests/conftest.py, tests/test_db_unit.py, docs/env-vars.md]
    covers: [AC-002.3, AC-002.4, AC-002.5]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Store tasks in Postgres, answer 503 when it is unreachable, check it in /ready
    files: [src/taskboard29_api/tasks.py, src/taskboard29_api/main.py, tests/conftest.py, tests/test_tasks_unit.py]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7]
    parallel_safe: true
    depends_on: [t1]
    done: true
---

# Plan — 002 Keep tasks in Postgres and report the database in readiness

Two tasks in sequence: t2 imports `db.py` and uses the test database t1 creates, and both change `tests/conftest.py`. The binding contract, interfaces and test hooks are in [design.md](design.md).

## t1 — Add the Postgres connection layer and a throwaway test database

**Files:** pyproject.toml, uv.lock, devbox.json, src/taskboard29_api/db.py, tests/conftest.py, tests/test_db_unit.py, docs/env-vars.md
**Covers:** AC-002.3, AC-002.4, AC-002.5
**Goal:** The service can open a bounded, short-lived Postgres connection from `DATABASE_URL` and check readiness with `SELECT 1`, mapping every connectivity failure to `TaskStoreUnavailable`; the test suite has a real throwaway Postgres. Nothing is wired into the app yet, so all existing tests keep passing.

**Implementation notes:**
- `pyproject.toml`: add `"psycopg[binary]>=3.2"` to `dependencies`. Do not run `uv add`/`pip`; the devbox init hook (`uv sync --all-extras`) relocks on the next `devbox run`; commit the resulting `uv.lock`.
- `devbox.json`: add `"postgresql@16"` to `packages` only; do not touch any recipe.
- `db.py` exactly as the design's "Python interfaces": `TaskStoreUnavailable`, `database_url()`, the `connect(statement_timeout_ms=5000)` context manager (`connect_timeout=2` as keyword, `options=f"-c statement_timeout={ms}"`, maps `psycopg.OperationalError`/`InterfaceError` from connecting and from inside the block, closes the connection), `ping()` (`connect(2000)` + `SELECT 1`, logs `ready_check_failed` with the error class, returns `False`, never raises).
- Never log or include `DATABASE_URL` in exception messages.
- `tests/conftest.py`: add `postgres_url` (session; `TEST_DATABASE_URL` or `initdb -U postgres --auth=trust` + `pg_ctl start -w` in a `tmp_path_factory` dir with `-c listen_addresses=127.0.0.1 -c port=<free port> -c unix_socket_directories=''`; `pg_ctl stop -m immediate` at teardown; `pytest.fail` with the design's message when `pg_ctl` is missing), autouse `_database` (setenv + `TRUNCATE tasks RESTART IDENTITY` only when `to_regclass('tasks')` is not null), the constant `UNREACHABLE_DATABASE_URL` and the `db_down` fixture. Keep the existing in-memory `_clear_task_store` fixture and `client` fixture unchanged in this task.
- `tests/test_db_unit.py`: `database_url()` unset/empty/set; `connect()` raises `TaskStoreUnavailable` with no URL and with `UNREACHABLE_DATABASE_URL`; `connect()` works against `postgres_url`; a `pg_sleep(1)` under `statement_timeout_ms=100` raises `TaskStoreUnavailable`; `ping()` true/false; the error message does not contain the URL.
- `docs/env-vars.md`: a `Database` section with `DATABASE_URL` (no default; unset means `/tasks` and `/ready` answer `503`).

**Done when:** `tests/test_db_unit.py` and all existing tests pass and `devbox run ci` is green.

## t2 — Store tasks in Postgres, answer 503 when it is unreachable, check it in /ready

**Files:** src/taskboard29_api/tasks.py, src/taskboard29_api/main.py, tests/conftest.py, tests/test_tasks_unit.py
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7
**Goal:** `POST /tasks` and `GET /tasks` read and write the `tasks` table, so tasks survive restarts and are shared between instances; an unreachable database gives `503` on `/tasks` and `/ready` while `/health` stays `200`, and both recover at the next request.

**Implementation notes:**
- `tasks.py`: keep `TaskCreate` and `Task` and their validators; add to the title validator: `"\x00" in v` raises `ValueError` (design's departure). Replace the in-memory `TaskStore` with the Postgres one (`add`, `list`, `_schema_ready` flag, `ensure_schema` with the design's advisory lock and DDL); remove `clear()` and the module-level singleton.
- `get_task_store(request: Request) -> TaskStore` returns `request.app.state.task_store`; route signatures and response models stay as they are.
- `list()` selects `id::text, title, due_date ORDER BY seq` and maps `due_date` with `.isoformat()` or `None`.
- `main.py`: move app construction into `create_app()` (FastAPI, `MetricsMiddleware`, instrumentation when tracing is enabled, tasks router, the existing `/health`, `/ready`, `/ping`, `/metrics` routes, `app.state.task_store = TaskStore()`); keep `configure_logging`/`configure_tracing` at import; `app = create_app()`.
- Register an exception handler for `TaskStoreUnavailable`: `JSONResponse(503, {"detail": "The task store is unavailable."})`, logging `task_store_unavailable` with the error class.
- `/ready`: `200 {"status": "ready"}` when `db.ping()` is true, else `JSONResponse(503, {"status": "not ready"})`; `/health` unchanged.
- `tests/conftest.py`: remove `_clear_task_store`; `client` returns `TestClient(create_app())`.
- `tests/test_tasks_unit.py`: drop the in-memory-only tests (`clear`, copy semantics, singleton, independent stores); keep the model tests; add store tests against `postgres_url` (insert order, `due_date` round trip, schema created on first use and idempotent for a second store, NUL title rejected).
- mypy strict and ruff must pass (`devbox run quality`).

**Done when:** all acceptance tests for AC-002.1 to AC-002.7 pass, the spec 001 acceptance tests that still apply and the contract check pass, `tests/test_health.py` passes against the test database, and `devbox run ci` is green.
