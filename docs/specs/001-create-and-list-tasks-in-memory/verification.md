# Verification — 001 Create and list tasks in memory

**Result:** pass
**Commit:** 15691a0 · **Base:** 3616558 · **Trace:** 7/7 criteria named by tests (smoke: AC-001.1, AC-001.2, AC-001.6)

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks.py::test_create_task_with_title_only`, `tests/test_smoke_tasks.py::test_smoke_create_task` | `src/taskboard29_api/tasks.py:82`, `:57`, `:21` | asserts 201, non-empty string `id`, `title == "Buy milk"`, `due_date is None` |
| AC-001.2 | met | `tests/test_tasks.py::test_create_task_with_due_date_and_unique_ids`, `tests/test_smoke_tasks.py::test_smoke_create_task_with_due_date` | `src/taskboard29_api/tasks.py:30-38`, `:57` (uuid4) | asserts 201 twice, `due_date == "2026-12-31"`, distinct ids |
| AC-001.3 | met | `tests/test_tasks.py::test_invalid_title_is_rejected` (missing, `null`, `123`, `["a"]`, `""`, `"   "`, `"\t\n "`) | `src/taskboard29_api/tasks.py:20`, `:23-28` | asserts 422, a `detail` entry with `loc[0:2] == ["body","title"]`, list unchanged |
| AC-001.4 | met | `tests/test_tasks.py::test_title_of_201_characters_is_rejected`, `::test_title_of_200_characters_is_accepted` | `src/taskboard29_api/tasks.py:20` (`max_length=200`) | both bounds asserted; 201 chars leaves the list unchanged |
| AC-001.5 | met | `tests/test_tasks.py::test_invalid_due_date_is_rejected` (`"31.12.2026"`, `"2026-02-30"`, `"tomorrow"`, `20261231`, `"2026-1-5"`, `""`) | `src/taskboard29_api/tasks.py:21`, `:30-38` | asserts 422 naming `due_date`, list unchanged; `fromisoformat` ValueError becomes a 422 |
| AC-001.6 | met | `tests/test_tasks.py::test_list_returns_tasks_in_creation_order`, `tests/test_smoke_tasks.py::test_smoke_list_shows_a_before_b`, `::test_list_tasks_answers_with_an_array` | `src/taskboard29_api/tasks.py:58-64`, `:90-93` | asserts 200, A before B, each element equals the create response, keys exactly `id/title/due_date` |
| AC-001.7 | met | `tests/test_tasks.py::test_list_is_empty_on_a_fresh_start` | `src/taskboard29_api/tasks.py:54`, `:71` | asserts 200 and `== []`. The restart clause is the design's agreed test hook (fresh store per test through `tests/conftest.py`). The code confirms it: the store is a process-local list with no file or database I/O |

## Non-goals

- No persistence: the store is an in-memory list (`tasks.py:54`, `:71`). ✔
- No update, complete, delete or get-by-id routes: only `POST /tasks` and `GET /tasks` (`tasks.py:82`, `:90`). ✔
- No filtering, sorting or pagination parameters. ✔
- No sharing across replicas, no authentication, no cap on the number of tasks. ✔
- No template-owned layout changes: `main.py` gains only the import and `include_router` (2 lines). ✔

## Deviations from the plan

- `tests/test_tasks.py`, `tests/test_smoke_tasks.py`: no task lists them in `files`. Acceptable: these are the acceptance tests, committed red before the code.
- `tests/test_tasks_unit.py`: no task lists it in `files`. Acceptable: unit tests for internals, added after the code.
- `docs/specs/001-.../spec.md`, `plan.md`, `design.md`: spec workflow documents. Acceptable.
- Task t1 is `done: true`. The implementation follows the plan notes: StrictStr fields, the blank-title validator, the regex check plus `fromisoformat`, the lock-guarded store, the `get_task_store` dependency, and `task_created` logged with only `task_id`.

## Contract

Matches `design.md`. The routes, status codes (201 and 422), response fields and FastAPI's default 422 `detail[].loc` all match. Unknown fields are ignored (pydantic default) and the title is stored untrimmed. ✔

## Suppressions in acceptance tests

None. The two `# noqa: B008` comments are in `src/taskboard29_api/tasks.py:83` and `:91`, on the `Depends(get_task_store)` defaults, which is the standard FastAPI dependency idiom. They are false positives, and neither is in an acceptance test.

## Mutation check (report only)

13 of 14 mutants of the changed code were caught by the acceptance tests (93 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard29_api/tasks.py:34 return value → None`
