# Design — 001 Create and list tasks in memory

## Decisions

- One new module `taskboard29_api/tasks.py` holds the request/response models, the in-memory store and an `APIRouter`; `main.py` only includes the router. This is the smallest unit that extends the existing FastAPI app, and a later persistence spec replaces only the store class behind the same dependency.
- The store is a process-local list guarded by a `threading.Lock` (sync FastAPI handlers run in a thread pool), reached through the dependency `get_task_store()`. No cap, no sharing across replicas (Non-goals). Creation order is list order (A6, AC-001.6); a restart starts empty (AC-001.7).
- `id` is `str(uuid.uuid4())`: opaque, non-empty, unique without a counter (A2, AC-001.1, AC-001.2).
- Validation uses FastAPI's default `422` response (A5): the service has no other error format yet, and its `loc` names the field. No custom exception handler.
- `title` is `StrictStr` (so `123`, `true`, `null` are rejected rather than coerced), `min_length=1`, `max_length=200` counted in Python characters, plus a validator rejecting whitespace-only values; it is stored unchanged, not trimmed (A3, AC-001.3, AC-001.4).
- `due_date` is `StrictStr | None`, validated by `re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v)` and then `datetime.date.fromisoformat(v)`; the string is stored and returned as sent. Pydantic's `date` type is not used because it also accepts Unix timestamps and datetime strings, and `fromisoformat` alone accepts `20261231` (A4, AC-001.5). Past dates are accepted.
- Unknown request fields are ignored (pydantic default `extra="ignore"`, A7).
- Unattended choice: no ADR. The in-memory store is explicitly temporary and feature-local; persistence will get its own spec and ADR.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard29_api/tasks.py` | `TaskCreate`, `Task` models; `TaskStore` (add, list, clear); `get_task_store()` dependency; `router` with `POST /tasks`, `GET /tasks` | new |
| `src/taskboard29_api/main.py` | `app.include_router(tasks.router)` | changed |
| `tests/conftest.py` | autouse fixture that clears the process store before each test | changed |

## Contract

Both endpoints are unauthenticated (Non-goals) and use `application/json`.

### `POST /tasks`

Request body (JSON object; other fields ignored):

| Field | Type | Rules |
|---|---|---|
| `title` | string | required; not `null`; 1–200 characters; not whitespace-only; stored as sent |
| `due_date` | string or `null` | optional, default `null`; exactly `YYYY-MM-DD` (ASCII digits) and a real calendar date; past dates allowed |

Responses:

- `201` — the created task: `{"id": "<uuid4 string>", "title": "<as sent>", "due_date": "<YYYY-MM-DD as sent>" | null}` (AC-001.1, AC-001.2, AC-001.4).
- `422` — invalid input; no task is created (AC-001.3, AC-001.4, AC-001.5). Body is FastAPI's standard validation error:

  ```json
  {"detail": [{"type": "<error type>", "loc": ["body", "<field>"], "msg": "<text>", "input": <value>}]}
  ```

  For every invalid `title` case (missing, `null`, non-string, `""`, whitespace-only, 201 characters) at least one entry has `loc[0:2] == ["body", "title"]`; for every invalid `due_date` case (`"31.12.2026"`, `"2026-02-30"`, `"tomorrow"`, a non-string) at least one entry has `loc[0:2] == ["body", "due_date"]`. A body that is not a JSON object also answers `422` (with `loc` starting `["body"]`).

### `GET /tasks`

- `200` — JSON array of every task created in this process, oldest first, each element exactly `{"id", "title", "due_date"}` as the create response returned them (AC-001.6); `[]` after start (AC-001.7). No query parameters.

### Test hooks (for the testers)

- `taskboard29_api.tasks.get_task_store()` returns the process store; `TaskStore.clear()` empties it. `tests/conftest.py` gains an autouse fixture calling it before each test, so AC-001.7 ("just started") is a fresh store per test; "after restart" is the same observable state (a new process builds a new empty store).
- Smoke tests: the create cases (AC-001.1, AC-001.2, AC-001.6) are `@pytest.mark.smoke` + `@pytest.mark.writes` with titles `smoke-<uuid>`; on a deployed instance AC-001.6 asserts A before B among the listed elements, not that the list holds only them. Keep one read-only smoke check: `GET /tasks` answers `200` with a JSON array.

## Data

In memory only: `list[Task]` inside `TaskStore`, where `Task` is `id: str`, `title: str`, `due_date: str | None`. Lost on restart, per replica.

## Operations

- No new environment variables, ports or probes; no gitops change.
- The existing `MetricsMiddleware` records `/tasks` by route template. A create logs `task_created` with `task_id` only (no title, it is user data) via structlog.
