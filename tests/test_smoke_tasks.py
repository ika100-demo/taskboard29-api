"""Smoke tests for spec 001 (AC-001.1, AC-001.2, AC-001.6): reach the service by URL only."""

from __future__ import annotations

import uuid

import httpx
import pytest


@pytest.mark.smoke
def test_list_tasks_answers_with_an_array(smoke_base_url: str) -> None:  # AC-001.6
    response = httpx.get(smoke_base_url + "/tasks", timeout=10)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    response = httpx.post(smoke_base_url + "/tasks", json={"title": title}, timeout=10)
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str)
    assert body["id"] != ""
    assert body["title"] == title
    assert body["due_date"] is None


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task_with_due_date(smoke_base_url: str) -> None:  # AC-001.2
    payload = {"title": f"smoke-{uuid.uuid4()}", "due_date": "2026-12-31"}
    first = httpx.post(smoke_base_url + "/tasks", json=payload, timeout=10)
    second = httpx.post(smoke_base_url + "/tasks", json=payload, timeout=10)
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["due_date"] == "2026-12-31"
    assert first.json()["id"] != second.json()["id"]


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_list_shows_a_before_b(smoke_base_url: str) -> None:  # AC-001.6
    a = httpx.post(smoke_base_url + "/tasks", json={"title": f"smoke-{uuid.uuid4()}"}, timeout=10)
    b = httpx.post(smoke_base_url + "/tasks", json={"title": f"smoke-{uuid.uuid4()}"}, timeout=10)
    assert a.status_code == 201
    assert b.status_code == 201
    listed = httpx.get(smoke_base_url + "/tasks", timeout=10)
    assert listed.status_code == 200
    items = listed.json()
    ids = [task["id"] for task in items]
    assert ids.index(a.json()["id"]) < ids.index(b.json()["id"])
    assert a.json() in items
    assert b.json() in items
