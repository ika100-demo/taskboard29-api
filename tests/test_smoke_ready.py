"""Read-only smoke check of readiness: a deployed instance has its database."""

from __future__ import annotations

import httpx
import pytest


@pytest.mark.smoke
def test_ready_answers_ready_at_the_base_url(smoke_base_url: str) -> None:  # AC-002.5
    response = httpx.get(smoke_base_url + "/ready", timeout=10)
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
