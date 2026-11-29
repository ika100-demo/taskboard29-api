"""Acceptance tests for spec 001: create and list tasks in memory."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient


def _list(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/tasks")
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    return body


def _assert_names_field(response: Any, field: str) -> None:
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert any(list(entry["loc"][0:2]) == ["body", field] for entry in detail)


def test_create_task_with_title_only(client: TestClient) -> None:  # AC-001.1
    response = client.post("/tasks", json={"title": "Buy milk"})
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str)
    assert body["id"] != ""
    assert body["title"] == "Buy milk"
    assert body["due_date"] is None


def test_create_task_with_due_date_and_unique_ids(client: TestClient) -> None:  # AC-001.2
    first = client.post("/tasks", json={"title": "File taxes", "due_date": "2026-12-31"})
    second = client.post("/tasks", json={"title": "File taxes", "due_date": "2026-12-31"})
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["due_date"] == "2026-12-31"
    assert first.json()["id"] != second.json()["id"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": None},
        {"title": 123},
        {"title": ["a"]},
        {"title": ""},
        {"title": "   "},
        {"title": "\t\n "},
    ],
)
def test_invalid_title_is_rejected(client: TestClient, payload: dict[str, Any]) -> None:  # AC-001.3
    before = _list(client)
    response = client.post("/tasks", json=payload)
    _assert_names_field(response, "title")
    assert _list(client) == before


def test_title_of_201_characters_is_rejected(client: TestClient) -> None:  # AC-001.4
    before = _list(client)
    response = client.post("/tasks", json={"title": "x" * 201})
    _assert_names_field(response, "title")
    assert _list(client) == before


def test_title_of_200_characters_is_accepted(client: TestClient) -> None:  # AC-001.4
    response = client.post("/tasks", json={"title": "x" * 200})
    assert response.status_code == 201
    assert response.json()["title"] == "x" * 200


@pytest.mark.parametrize(
    "due_date",
    ["31.12.2026", "2026-02-30", "tomorrow", 20261231, "2026-1-5", ""],
)
def test_invalid_due_date_is_rejected(client: TestClient, due_date: Any) -> None:  # AC-001.5
    before = _list(client)
    response = client.post("/tasks", json={"title": "Task", "due_date": due_date})
    _assert_names_field(response, "due_date")
    assert _list(client) == before


def test_list_returns_tasks_in_creation_order(client: TestClient) -> None:  # AC-001.6
    a = client.post("/tasks", json={"title": "A"})
    b = client.post("/tasks", json={"title": "B", "due_date": "2026-01-02"})
    assert a.status_code == 201
    assert b.status_code == 201
    listed = _list(client)
    ids = [task["id"] for task in listed]
    assert ids.index(a.json()["id"]) < ids.index(b.json()["id"])
    assert a.json() in listed
    assert b.json() in listed
    for task in listed:
        assert set(task) == {"id", "title", "due_date"}


def test_list_is_empty_on_a_fresh_start() -> None:  # AC-001.7
    # A freshly started process has created nothing; the store is in memory only.
    from taskboard29_api.main import app

    with TestClient(app) as fresh:
        response = fresh.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []
