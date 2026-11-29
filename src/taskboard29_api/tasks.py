"""Tasks router with an in-memory store."""

from __future__ import annotations

import datetime
import re
import threading
import uuid

import structlog
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StrictStr, field_validator

logger = structlog.get_logger()


class TaskCreate(BaseModel):
    """Request body for creating a task."""

    title: StrictStr = Field(min_length=1, max_length=200)
    due_date: StrictStr | None = None

    @field_validator("title")
    @classmethod
    def _title_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("title must not be blank")
        return v

    @field_validator("due_date")
    @classmethod
    def _due_date_valid(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v):
            raise ValueError("due_date must be YYYY-MM-DD")
        datetime.date.fromisoformat(v)
        return v


class Task(BaseModel):
    """A stored task."""

    id: str
    title: str
    due_date: str | None


class TaskStore:
    """Thread-safe in-memory task store."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: list[Task] = []

    def add(self, data: TaskCreate) -> Task:
        task = Task(id=str(uuid.uuid4()), title=data.title, due_date=data.due_date)
        with self._lock:
            self._tasks.append(task)
        return task

    def list(self) -> list[Task]:
        with self._lock:
            return list(self._tasks)

    def clear(self) -> None:
        with self._lock:
            self._tasks.clear()


_store = TaskStore()


def get_task_store() -> TaskStore:
    """FastAPI dependency returning the process-wide store."""
    return _store


router = APIRouter()


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(data: TaskCreate, store: TaskStore = Depends(get_task_store)) -> Task:  # noqa: B008
    """Create a task."""
    task = store.add(data)
    logger.info("task_created", task_id=task.id)
    return task


@router.get("/tasks", response_model=list[Task])
def list_tasks(store: TaskStore = Depends(get_task_store)) -> list[Task]:  # noqa: B008
    """List tasks, oldest first."""
    return store.list()
