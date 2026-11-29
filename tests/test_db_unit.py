"""Unit tests of the Postgres connection layer (db.py)."""

from __future__ import annotations

import pytest

from taskboard29_api import db
from tests.conftest import UNREACHABLE_DATABASE_URL


def test_database_url_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert db.database_url() is None


def test_database_url_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    assert db.database_url() is None


def test_database_url_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@h/d")
    assert db.database_url() == "postgresql://u@h/d"


def test_connect_without_url_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(db.TaskStoreUnavailable), db.connect():
        pass


def test_connect_unreachable_raises(db_down: None) -> None:
    with pytest.raises(db.TaskStoreUnavailable), db.connect():
        pass


def test_connect_works(postgres_url: str) -> None:
    with db.connect() as conn:
        row = conn.execute("SELECT 1").fetchone()
    assert row == (1,)
    assert conn.closed


def test_statement_timeout_raises(postgres_url: str) -> None:
    with pytest.raises(db.TaskStoreUnavailable), db.connect(statement_timeout_ms=100) as conn:
        conn.execute("SELECT pg_sleep(1)")


def test_ping_true(postgres_url: str) -> None:
    assert db.ping() is True


def test_ping_false(db_down: None) -> None:
    assert db.ping() is False


def test_error_message_has_no_url(monkeypatch: pytest.MonkeyPatch) -> None:
    secret_url = "postgresql://postgres:s3cret-pw@127.0.0.1:1/postgres"  # pragma: allowlist secret
    monkeypatch.setenv("DATABASE_URL", secret_url)
    with pytest.raises(db.TaskStoreUnavailable) as info, db.connect():
        pass
    assert "s3cret-pw" not in str(info.value)
    assert secret_url not in str(info.value)
    assert UNREACHABLE_DATABASE_URL not in str(info.value)
