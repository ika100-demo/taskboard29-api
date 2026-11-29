"""Helpers of the spec 002 acceptance tests: a throwaway Postgres and app instances.

Everything here is called from the test bodies (never from fixtures) so that a missing piece
(no Postgres binaries, no `create_app`) shows as a failed test, not a setup error. Follows the
"Test hooks" of design.md; the conftest fixtures of the same name are built later by t1/t2.
"""

from __future__ import annotations

import atexit
import os
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

UNREACHABLE_DATABASE_URL = "postgresql://postgres@127.0.0.1:1/postgres"

_state: dict[str, Any] = {}


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _stop_cluster() -> None:
    datadir = _state.get("datadir")
    if datadir and shutil.which("pg_ctl"):
        subprocess.run(["pg_ctl", "stop", "-m", "immediate", "-D", datadir], check=False)
    if datadir:
        shutil.rmtree(Path(datadir).parent, ignore_errors=True)


def postgres_url() -> str:
    """URL of a throwaway Postgres: TEST_DATABASE_URL, else an initdb/pg_ctl cluster."""
    if "url" in _state:
        return str(_state["url"])
    configured = os.environ.get("TEST_DATABASE_URL")
    if configured:
        _state["url"] = configured
        return configured
    if not (shutil.which("pg_ctl") and shutil.which("initdb")):
        pytest.fail("Postgres binaries not found: run the tests with devbox run test")
    root = tempfile.mkdtemp(prefix="pg-acceptance-")
    datadir = str(Path(root) / "data")
    _state["datadir"] = datadir
    atexit.register(_stop_cluster)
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
    _state["url"] = f"postgresql://postgres@127.0.0.1:{port}/postgres"
    return str(_state["url"])


def use_database(monkeypatch: pytest.MonkeyPatch) -> str:
    """Point DATABASE_URL at the throwaway database, emptied of tasks; return the URL."""
    url = postgres_url()
    try:
        import psycopg
    except ImportError:
        pytest.fail("psycopg is not installed: the Postgres driver is missing")
    with psycopg.connect(url, autocommit=True) as conn:
        row = conn.execute("SELECT to_regclass('tasks')").fetchone()
        if row is not None and row[0] is not None:
            conn.execute("TRUNCATE tasks RESTART IDENTITY")
    monkeypatch.setenv("DATABASE_URL", url)
    return url


def database_down(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", UNREACHABLE_DATABASE_URL)


def new_instance() -> TestClient:
    """A fresh service instance (`create_app()`), as "a restart" or "a second instance"."""
    from taskboard29_api import main

    factory = getattr(main, "create_app", None)
    if factory is None:
        pytest.fail("taskboard29_api.main.create_app() does not exist yet")
    return TestClient(factory())
