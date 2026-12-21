from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.core.config import settings
from app.core.database import get_db

HEALTH_URL = "/api/v1/health"


def _session(fail_database: bool = False, fail_cache: bool = False) -> MagicMock:
    """Mock session whose queries fail for the selected health checks."""

    def execute(statement):
        sql = str(statement)
        if "cache_entries" in sql:
            if fail_cache:
                raise ProgrammingError(sql, {}, Exception("relation does not exist"))
        elif fail_database:
            raise OperationalError(sql, {}, Exception("connection lost"))
        return MagicMock()

    session = MagicMock()
    session.execute.side_effect = execute
    return session


@pytest.fixture
def health_client(app):
    def use(session: MagicMock) -> TestClient:
        def override_get_db():
            yield session

        app.dependency_overrides[get_db] = override_get_db
        return TestClient(app)

    return use


def test_health_reports_ok_when_database_and_cache_checks_pass(health_client):
    response = health_client(_session()).get(HEALTH_URL)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"] == {"database": "ok", "cache": "ok"}


def test_health_reports_error_when_database_check_fails(health_client):
    response = health_client(_session(fail_database=True)).get(HEALTH_URL)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "error"
    assert body["checks"] == {"database": "error", "cache": "ok"}


def test_health_reports_error_when_only_cache_check_fails(health_client):
    response = health_client(_session(fail_cache=True)).get(HEALTH_URL)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "error"
    assert body["checks"] == {"database": "ok", "cache": "error"}


def test_health_reports_error_when_both_checks_fail(health_client):
    response = health_client(_session(fail_database=True, fail_cache=True)).get(HEALTH_URL)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "error"
    assert body["checks"] == {"database": "error", "cache": "error"}


def test_health_runs_database_probe_then_cache_table_probe(health_client):
    session = _session()

    health_client(session).get(HEALTH_URL)

    queries = [str(call.args[0]) for call in session.execute.call_args_list]
    assert queries == ["SELECT 1", "SELECT 1 FROM cache_entries WHERE 1=0"]


def test_health_response_has_documented_fields_only(health_client):
    body = health_client(_session()).get(HEALTH_URL).json()

    assert set(body) == {"status", "version", "checks", "timestamp"}
    assert set(body["checks"]) == {"database", "cache"}


def test_health_reports_configured_version(health_client):
    body = health_client(_session()).get(HEALTH_URL).json()

    assert body["version"] == settings.VERSION


def test_health_timestamp_is_utc_iso_8601(health_client):
    body = health_client(_session()).get(HEALTH_URL).json()

    timestamp = datetime.fromisoformat(body["timestamp"])
    assert timestamp.utcoffset() == timedelta(0)
