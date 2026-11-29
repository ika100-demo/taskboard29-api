"""Tasks router with a Postgres-backed store."""

from __future__ import annotations

import datetime
import re
import uuid
from typing import Any, LiteralString

import psycopg
import structlog
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, StrictStr, field_validator

from . import db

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
        if "\x00" in v:
            raise ValueError("title must not contain NUL")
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


_SCHEMA_LOCK_KEY = 2900020001

_CREATE_TABLE: LiteralString = """
CREATE TABLE IF NOT EXISTS tasks (
    seq        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         UUID        NOT NULL UNIQUE,
    title      TEXT        NOT NULL,
    due_date   DATE        NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


def ensure_schema(conn: psycopg.Connection[tuple[Any, ...]]) -> None:
    """Create the tasks table if missing; call inside a transaction (the lock is transactional)."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK_KEY,))
    conn.execute(_CREATE_TABLE)


class TaskStore:
    """Postgres-backed task store; one short-lived connection per call."""

    def __init__(self) -> None:
        self._schema_ready = False

    def add(self, data: TaskCreate) -> Task:
        task_id = str(uuid.uuid4())
        due = datetime.date.fromisoformat(data.due_date) if data.due_date is not None else None
        with db.connect() as conn, conn.transaction():
            if not self._schema_ready:
                ensure_schema(conn)
            conn.execute(
                "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s)",
                (task_id, data.title, due),
            )
        self._schema_ready = True
        return Task(id=task_id, title=data.title, due_date=data.due_date)

    def list(self) -> list[Task]:
        with db.connect() as conn, conn.transaction():
            if not self._schema_ready:
                ensure_schema(conn)
            cur = conn.execute("SELECT id::text, title, due_date FROM tasks ORDER BY seq")
            rows = cur.fetchall()
        self._schema_ready = True
        return [
            Task(id=r[0], title=r[1], due_date=r[2].isoformat() if r[2] is not None else None)
            for r in rows
        ]


def get_task_store(request: Request) -> TaskStore:
    """FastAPI dependency returning the application's store."""
    store: TaskStore = request.app.state.task_store
    return store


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
