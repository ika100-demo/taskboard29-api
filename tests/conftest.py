"""Shared pytest fixtures."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from taskboard29_api.main import app
from taskboard29_api.tasks import get_task_store

UNREACHABLE_DATABASE_URL = "postgresql://postgres@127.0.0.1:1/postgres"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="session")
def postgres_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """URL of a throwaway Postgres: TEST_DATABASE_URL, else an initdb/pg_ctl cluster."""
    configured = os.environ.get("TEST_DATABASE_URL")
    if configured:
        yield configured
        return
    if not (shutil.which("pg_ctl") and shutil.which("initdb")):
        pytest.fail("Postgres binaries not found: run the tests with devbox run test")
    root = tmp_path_factory.mktemp("pg")
    datadir = str(root / "data")
    subprocess.run(
        ["initdb", "-U", "postgres", "--auth=trust", "-D", datadir],
        check=True,
        capture_output=True,
    )
    port = _free_port()
    opts = f"-c listen_addresses=127.0.0.1 -c port={port} -c unix_socket_directories=''"
    subprocess.run(
        ["pg_ctl", "start", "-w", "-D", datadir, "-o", opts, "-l", str(Path(root) / "log")],
        check=True,
        capture_output=True,
    )
    try:
        yield f"postgresql://postgres@127.0.0.1:{port}/postgres"
    finally:
        subprocess.run(["pg_ctl", "stop", "-m", "immediate", "-D", datadir], check=False)


@pytest.fixture(autouse=True)
def _database(postgres_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point DATABASE_URL at the throwaway database, emptied of tasks."""
    with psycopg.connect(postgres_url, autocommit=True) as conn:
        row = conn.execute("SELECT to_regclass('tasks')").fetchone()
        if row is not None and row[0] is not None:
            conn.execute("TRUNCATE tasks RESTART IDENTITY")
    monkeypatch.setenv("DATABASE_URL", postgres_url)


@pytest.fixture()
def db_down(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the database unreachable for the test."""
    monkeypatch.setenv("DATABASE_URL", UNREACHABLE_DATABASE_URL)


@pytest.fixture(autouse=True)
def _clear_task_store() -> None:
    """Start every test with an empty task store."""
    get_task_store().clear()


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the FastAPI application."""
    return TestClient(app)
