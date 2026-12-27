from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.v1.services import tournaments as tournaments_service
from app.core import database
from app.schemas.errors import (
    error_response,
    validation_error_handler,
)

ADMIN_URL = "/api/v1/admin/tournaments/refresh-standings"


def assert_envelope(response, status: int, code: str) -> dict:
    """Check the standard error body and return its error object."""
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"status", "code", "message"}
    assert body["error"]["status"] == status
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str)
    assert body["error"]["message"]
    return body["error"]


def test_error_response_builds_the_envelope():
    response = error_response(418, "TEAPOT", "Short and stout", headers={"X-Test": "1"})

    assert response.status_code == 418
    assert response.body == b'{"error":{"status":418,"code":"TEAPOT","message":"Short and stout"}}'
    assert response.headers["X-Test"] == "1"


def test_invalid_query_parameter_returns_validation_envelope(client):
    response = client.get("/api/v1/tournaments/1/standings?group=Z")

    error = assert_envelope(response, 422, "VALIDATION_ERROR")
    assert error["message"] == "Invalid request: query.group"


def test_validation_message_names_each_invalid_parameter_once(client):
    response = client.get("/api/v1/tournaments/0/standings?group=AZ")

    error = assert_envelope(response, 422, "VALIDATION_ERROR")
    assert error["message"] == "Invalid request: path.tournament_id, query.group"


def test_validation_message_does_not_echo_submitted_values(client):
    response = client.get("/api/v1/tournaments/1/standings?group=<script>")

    error = assert_envelope(response, 422, "VALIDATION_ERROR")
    assert "<script>" not in response.text
    assert error["message"] == "Invalid request: query.group"


def test_validation_message_without_locations_is_generic():
    exc = MagicMock()
    exc.errors.return_value = [{"loc": ()}]

    response = validation_error_handler(MagicMock(), exc)

    assert response.status_code == 422
    assert b'"message":"Invalid request"' in response.body


def test_missing_admin_authorization_header_returns_validation_envelope(client):
    response = client.post(ADMIN_URL)

    error = assert_envelope(response, 422, "VALIDATION_ERROR")
    assert error["message"] == "Invalid request: header.authorization"


def test_wrong_admin_token_still_returns_unauthorized_envelope(client):
    response = client.post(ADMIN_URL, headers={"Authorization": "Bearer wrong"})

    assert_envelope(response, 403, "UNAUTHORIZED")


def test_unknown_route_returns_not_found_envelope(client):
    response = client.get("/api/v1/does-not-exist")

    error = assert_envelope(response, 404, "NOT_FOUND")
    assert error["message"] == "Not found"


def test_wrong_method_returns_method_not_allowed_envelope_and_allow_header(client):
    response = client.delete("/api/v1/tournaments")

    error = assert_envelope(response, 405, "METHOD_NOT_ALLOWED")
    assert error["message"] == "Method not allowed"
    assert response.headers["allow"] == "GET"


def test_unhandled_exception_returns_internal_error_envelope(app, mocker):
    mocker.patch.object(
        tournaments_service,
        "get_tournaments",
        side_effect=RuntimeError("database password is abc123"),
    )

    response = TestClient(app, raise_server_exceptions=False).get("/api/v1/tournaments")

    error = assert_envelope(response, 500, "INTERNAL_ERROR")
    assert error["message"] == "Internal server error"
    assert "abc123" not in response.text


def test_unhandled_exception_is_still_raised_for_error_reporting(app, mocker):
    # Sentry reports exceptions that ServerErrorMiddleware re-raises after the response
    mocker.patch.object(tournaments_service, "get_tournaments", side_effect=RuntimeError("boom"))

    with pytest.raises(RuntimeError, match="^boom$"):
        TestClient(app).get("/api/v1/tournaments")


@pytest.fixture
def unavailable_database(app, mocker):
    """Use the real get_db with a session whose connection cannot be opened."""
    app.dependency_overrides.clear()
    session = MagicMock()
    session.connection.side_effect = OperationalError("SELECT 1", {}, Exception("refused"))
    mocker.patch.object(database, "SessionLocal", return_value=session)
    return session


@pytest.mark.parametrize("url", ["/api/v1/tournaments", "/api/v1/health"])
def test_unavailable_database_returns_service_unavailable_envelope(
    client, unavailable_database, url
):
    response = client.get(url)

    error = assert_envelope(response, 503, "SERVICE_UNAVAILABLE")
    assert error["message"] == "Database temporarily unavailable"
    unavailable_database.close.assert_called_once()
