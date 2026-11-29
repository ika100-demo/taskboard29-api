"""Postgres connection layer: one short-lived connection per use, errors mapped to one exception."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
import structlog

logger = structlog.get_logger()


class TaskStoreUnavailable(Exception):  # noqa: N818 - name fixed by the design's interface
    """The database cannot be reached or answered too slowly."""


def database_url() -> str | None:
    """DATABASE_URL from the environment, read on every call; empty counts as unset."""
    return os.environ.get("DATABASE_URL") or None


@contextmanager
def connect(statement_timeout_ms: int = 5000) -> Iterator[psycopg.Connection[tuple[Any, ...]]]:
    """Open a connection, close it on exit; connection failures become TaskStoreUnavailable.

    Messages never carry the URL (it contains the password).
    """
    url = database_url()
    if url is None:
        raise TaskStoreUnavailable("DATABASE_URL is not set")
    try:
        conn = psycopg.connect(
            url,
            connect_timeout=2,
            options=f"-c statement_timeout={int(statement_timeout_ms)}",
        )
    except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
        raise TaskStoreUnavailable(type(exc).__name__) from None
    try:
        with conn:
            yield conn
    except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
        raise TaskStoreUnavailable(type(exc).__name__) from None
    finally:
        conn.close()


def ping() -> bool:
    """True when `SELECT 1` succeeds within the readiness timeouts; never raises."""
    try:
        with connect(2000) as conn:
            conn.execute("SELECT 1")
    except Exception as exc:
        logger.warning("ready_check_failed", error=type(exc).__name__)
        return False
    return True
