---
spec_id: 001-create-and-list-tasks-in-memory
shape: service-python
spec_hash: aef968866ff7
summary: In-memory POST /tasks and GET /tasks with title and optional due date
tasks:
  - id: t1
    title: Add tasks router with in-memory store and wire it into the app
    files: [src/taskboard29_api/tasks.py, src/taskboard29_api/main.py, tests/conftest.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7]
    parallel_safe: true
    depends_on: []
    done: true
---

# Plan — 001 Create and list tasks in memory

One task: the module, its wiring and the test reset fixture are only checkable together, and the whole change is one focused pass. See [design.md](design.md) for the binding contract.

## t1 — Add tasks router with in-memory store and wire it into the app

**Files:** src/taskboard29_api/tasks.py, src/taskboard29_api/main.py, tests/conftest.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7
**Goal:** Clients can create tasks with a title and optional due date and list them in creation order, held in process memory, with `422` validation errors naming the field, exactly as the design's contract states.

**Implementation notes:**
- `tasks.py`: `TaskCreate(BaseModel)` with `title: StrictStr = Field(min_length=1, max_length=200)` and `due_date: StrictStr | None = None`; a `field_validator("title")` raising `ValueError` when `not v.strip()`; a `field_validator("due_date")` that requires `re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v)` and `datetime.date.fromisoformat(v)` to succeed, returning `v` unchanged. Never trim the title.
- `Task(BaseModel)`: `id: str`, `title: str`, `due_date: str | None`.
- `TaskStore`: `add(data: TaskCreate) -> Task` (id `str(uuid.uuid4())`, append), `list() -> list[Task]` (copy), `clear() -> None`; all under one `threading.Lock`.
- Module-level single store; `get_task_store() -> TaskStore` returns it (FastAPI dependency).
- `router = APIRouter()`: `POST /tasks` (`status_code=201`, `response_model=Task`) and `GET /tasks` (`response_model=list[Task]`), sync handlers taking the store via `Depends(get_task_store)`.
- Log `task_created` with `task_id` through structlog; do not log the title.
- `main.py`: `from .tasks import router as tasks_router`; `app.include_router(tasks_router)` after the middleware setup. Nothing else changes.
- `tests/conftest.py`: add an autouse fixture that calls `get_task_store().clear()` before each test; keep the existing `client` fixture unchanged.
- mypy strict and ruff must pass (`devbox run quality`).

**Done when:** all acceptance tests for AC-001.1 to AC-001.7 pass, the existing tests (health, metrics, tracing, contract) still pass, and `devbox run ci` is green.
