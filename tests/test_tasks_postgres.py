"""Acceptance tests of spec 002: tasks kept in Postgres, 503 and /ready when it is unreachable."""

from __future__ import annotations

import time
import uuid
from typing import Any

import pytest
from acceptance_db import database_down, new_instance, use_database

UNAVAILABLE = {"detail": "The task store is unavailable."}


def test_tasks_survive_a_restart_in_order(monkeypatch: pytest.MonkeyPatch) -> None:  # AC-002.1
    use_database(monkeypatch)
    first = new_instance()
    a = first.post("/tasks", json={"title": "A", "due_date": "2026-12-31"})
    b = first.post("/tasks", json={"title": "B"})
    assert a.status_code == 201
    assert b.status_code == 201
    restarted = new_instance()
    response = restarted.get("/tasks")
    assert response.status_code == 200
    assert response.json() == [a.json(), b.json()]


def test_two_instances_share_the_database(monkeypatch: pytest.MonkeyPatch) -> None:  # AC-002.2
    use_database(monkeypatch)
    one = new_instance()
    two = new_instance()
    a = one.post("/tasks", json={"title": "A", "due_date": "2026-01-02"})
    b = two.post("/tasks", json={"title": "B"})
    c = one.post("/tasks", json={"title": "C"})
    assert [r.status_code for r in (a, b, c)] == [201, 201, 201]
    assert two.get("/tasks").json() == [a.json(), b.json(), c.json()]
    assert one.get("/tasks").json() == [a.json(), b.json(), c.json()]


def test_database_down_gives_503_and_stores_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # AC-002.3
    url = use_database(monkeypatch)
    app = new_instance()
    database_down(monkeypatch)
    title = f"rejected-{uuid.uuid4()}"
    started = time.monotonic()
    posted = app.post("/tasks", json={"title": title})
    listed = app.get("/tasks")
    assert time.monotonic() - started < 10
    assert posted.status_code == 503
    assert posted.json() == UNAVAILABLE
    assert listed.status_code == 503
    assert listed.json() == UNAVAILABLE
    monkeypatch.setenv("DATABASE_URL", url)
    back = app.get("/tasks")
    assert back.status_code == 200
    assert title not in [task["title"] for task in back.json()]


def test_ready_is_503_and_health_200_when_database_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # AC-002.4
    use_database(monkeypatch)
    database_down(monkeypatch)
    app = new_instance()  # the service starts while the database is unreachable
    ready = app.get("/ready")
    assert ready.status_code == 503
    assert ready.json() == {"status": "not ready"}
    health = app.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}


def test_service_recovers_when_db_is_back(monkeypatch: pytest.MonkeyPatch) -> None:  # AC-002.5
    url = use_database(monkeypatch)
    database_down(monkeypatch)
    app = new_instance()
    assert app.get("/ready").status_code == 503
    monkeypatch.setenv("DATABASE_URL", url)
    deadline = time.monotonic() + 30
    ready = app.get("/ready")
    while ready.status_code != 200 and time.monotonic() < deadline:
        time.sleep(1)
        ready = app.get("/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}
    created = app.post("/tasks", json={"title": "after the outage"})
    assert created.status_code == 201
    listed = app.get("/tasks")
    assert listed.status_code == 200
    assert listed.json() == [created.json()]


@pytest.mark.parametrize("due_date", ["2026-12-31", None])
def test_created_task_is_listed_last(
    monkeypatch: pytest.MonkeyPatch, due_date: str | None
) -> None:  # AC-002.6
    use_database(monkeypatch)
    app = new_instance()
    earlier = app.post("/tasks", json={"title": "earlier"})
    assert earlier.status_code == 201
    created = app.post("/tasks", json={"title": "Buy milk", "due_date": due_date})
    assert created.status_code == 201
    body = created.json()
    assert isinstance(body["id"], str)
    assert body["id"] != ""
    assert body["title"] == "Buy milk"
    assert body["due_date"] == due_date
    listed = app.get("/tasks")
    assert listed.status_code == 200
    assert listed.json()[-1] == body
    assert listed.json()[0] == earlier.json()


@pytest.mark.parametrize(
    ("payload", "error_type"),
    [
        ({}, "missing"),
        ({"title": ""}, "string_too_short"),
        ({"title": "x" * 201}, "string_too_long"),
    ],
)
def test_invalid_title_gives_422_and_stores_nothing(
    monkeypatch: pytest.MonkeyPatch, payload: dict[str, Any], error_type: str
) -> None:  # AC-002.7
    use_database(monkeypatch)
    app = new_instance()
    response = app.post("/tasks", json=payload)
    assert response.status_code == 422
    entries = [e for e in response.json()["detail"] if e["loc"] == ["body", "title"]]
    assert len(entries) == 1
    assert entries[0]["type"] == error_type
    assert isinstance(entries[0]["msg"], str)
    assert entries[0]["msg"] != ""
    listed = app.get("/tasks")
    assert listed.status_code == 200
    assert listed.json() == []
