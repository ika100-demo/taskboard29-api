"""Shared pytest fixtures."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from taskboard29_api.main import app
from taskboard29_api.tasks import get_task_store


@pytest.fixture(autouse=True)
def _clear_task_store() -> None:
    """Start every test with an empty task store."""
    get_task_store().clear()


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the FastAPI application."""
    return TestClient(app)
