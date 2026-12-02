from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app import quota


@pytest.fixture(autouse=True)
def memory_only(monkeypatch):
    quota._memory.clear()
    monkeypatch.setenv("DAILY_RUNS_PER_USER", "2")
    monkeypatch.setenv("DAILY_RUNS_TOTAL", "3")
    with patch("app.quota.connect", side_effect=OSError("no database")):
        yield
    quota._memory.clear()


def test_user_limit_returns_429():
    quota.consume_run("a")
    quota.consume_run("a")
    with pytest.raises(HTTPException) as err:
        quota.consume_run("a")
    assert err.value.status_code == 429


def test_total_limit_applies_across_users():
    for user in ("a", "a", "b"):
        quota.consume_run(user)
    with pytest.raises(HTTPException, match="service"):
        quota.consume_run("c")


def test_zero_disables_new_runs(monkeypatch):
    monkeypatch.setenv("DAILY_RUNS_TOTAL", "0")
    with pytest.raises(HTTPException):
        quota.consume_run("a")


def test_student_cannot_run_multi_agent_through_async():
    from fastapi.testclient import TestClient

    from app.auth import Principal, Role, get_principal
    from app.main import app

    app.dependency_overrides[get_principal] = lambda: Principal(sub="s1", role=Role.student)
    try:
        response = TestClient(app).post(
            "/debate/async", json={"claim": {"claim": "x"}, "multi_agent": True}
        )
        if response.status_code == 422:
            response = TestClient(app).post("/debate/async", json={"claim": "x", "multi_agent": True})
    finally:
        app.dependency_overrides.pop(get_principal, None)
    assert response.status_code == 403
