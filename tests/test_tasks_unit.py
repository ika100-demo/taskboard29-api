"""Unit tests for the internals of taskboard29_api.tasks."""

from __future__ import annotations

import psycopg
import pytest
from pydantic import ValidationError

from taskboard29_api.db import TaskStoreUnavailable
from taskboard29_api.tasks import Task, TaskCreate, TaskStore


def test_due_date_defaults_to_none() -> None:
    assert TaskCreate(title="a").due_date is None


def test_due_date_explicit_none_is_accepted() -> None:
    assert TaskCreate(title="a", due_date=None).due_date is None


def test_due_date_json_null_is_accepted() -> None:
    assert TaskCreate.model_validate_json('{"title": "a", "due_date": null}').due_date is None


def test_due_date_valid_is_kept() -> None:
    assert TaskCreate(title="a", due_date="2026-02-28").due_date == "2026-02-28"


@pytest.mark.parametrize("value", ["2026-2-28", "28-02-2026", "2026/02/28", "", "2026-02-28T00"])
def test_due_date_bad_format_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        TaskCreate(title="a", due_date=value)


@pytest.mark.parametrize("value", ["2026-02-30", "2026-13-01", "2026-00-10"])
def test_due_date_impossible_date_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        TaskCreate(title="a", due_date=value)


def test_due_date_non_string_rejected() -> None:
    with pytest.raises(ValidationError):
        TaskCreate.model_validate({"title": "a", "due_date": 20260228})


@pytest.mark.parametrize("title", ["", " ", "   ", "\t\n"])
def test_blank_title_rejected(title: str) -> None:
    with pytest.raises(ValidationError):
        TaskCreate(title=title)


def test_title_length_bounds() -> None:
    assert TaskCreate(title="x" * 200).title == "x" * 200
    with pytest.raises(ValidationError):
        TaskCreate(title="x" * 201)


def test_non_string_title_rejected() -> None:
    with pytest.raises(ValidationError):
        TaskCreate.model_validate({"title": 5})


def test_title_is_not_trimmed() -> None:
    assert TaskCreate(title="  padded  ").title == "  padded  "
    task = TaskStore().add(TaskCreate(title="  padded  "))
    assert task.title == "  padded  "


def test_store_add_returns_task_with_fields() -> None:
    task = TaskStore().add(TaskCreate(title="a", due_date="2026-01-01"))
    assert isinstance(task, Task)
    assert task.title == "a"
    assert task.due_date == "2026-01-01"
    assert task.id


def test_store_add_without_due_date() -> None:
    assert TaskStore().add(TaskCreate(title="a")).due_date is None


def test_store_ids_are_unique() -> None:
    store = TaskStore()
    ids = [store.add(TaskCreate(title="same")).id for _ in range(50)]
    assert len(set(ids)) == 50


def test_store_list_keeps_insertion_order() -> None:
    store = TaskStore()
    for title in ("a", "b", "c"):
        store.add(TaskCreate(title=title))
    assert [t.title for t in store.list()] == ["a", "b", "c"]


def test_store_list_empty() -> None:
    assert TaskStore().list() == []


def test_nul_title_rejected() -> None:
    with pytest.raises(ValidationError):
        TaskCreate(title="a\x00b")


def test_store_due_date_round_trip() -> None:
    store = TaskStore()
    store.add(TaskCreate(title="a", due_date="2026-02-28"))
    store.add(TaskCreate(title="b"))
    assert [t.due_date for t in store.list()] == ["2026-02-28", None]


def test_store_creates_schema_on_first_use(postgres_url: str) -> None:
    with psycopg.connect(postgres_url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS tasks")
    store = TaskStore()
    assert store._schema_ready is False
    assert store.list() == []
    assert store._schema_ready is True


def test_store_schema_creation_is_idempotent_for_second_store() -> None:
    first, second = TaskStore(), TaskStore()
    first.add(TaskCreate(title="a"))
    second.add(TaskCreate(title="b"))
    assert [t.title for t in second.list()] == ["a", "b"]


def test_store_unavailable_without_database(db_down: None) -> None:
    with pytest.raises(TaskStoreUnavailable):
        TaskStore().list()
