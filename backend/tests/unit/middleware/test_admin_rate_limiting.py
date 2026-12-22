import pytest

from app.api.v1.services import refresh_matches as refresh_matches_service
from app.api.v1.services import refresh_standings as refresh_standings_service

STANDINGS_URL = "/api/v1/admin/tournaments/refresh-standings"
MATCHES_URL = "/api/v1/admin/tournaments/refresh-matches"
VALID = {"Authorization": "Bearer test_token"}
WRONG = {"Authorization": "Bearer wrong_token"}


@pytest.fixture(autouse=True)
def stub_refresh_services(mocker):
    mocker.patch.object(refresh_standings_service, "refresh_standings", return_value={})
    mocker.patch.object(refresh_matches_service, "refresh_matches", return_value={})


def assert_rate_limited(response):
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"


def test_valid_admin_requests_are_limited_to_three_per_minute(client):
    statuses = [client.post(STANDINGS_URL, headers=VALID).status_code for _ in range(3)]

    assert statuses == [200, 200, 200]
    assert_rate_limited(client.post(STANDINGS_URL, headers=VALID))


def test_wrong_token_requests_are_rate_limited(client):
    statuses = [client.post(STANDINGS_URL, headers=WRONG).status_code for _ in range(3)]

    assert statuses == [403, 403, 403]
    assert_rate_limited(client.post(STANDINGS_URL, headers=WRONG))


def test_missing_authorization_requests_are_rate_limited(client):
    statuses = [client.post(STANDINGS_URL).status_code for _ in range(3)]

    assert statuses == [422, 422, 422]
    assert_rate_limited(client.post(STANDINGS_URL))


def test_valid_token_is_rejected_once_failed_attempts_reach_the_limit(client):
    for _ in range(3):
        client.post(STANDINGS_URL, headers=WRONG)

    assert_rate_limited(client.post(STANDINGS_URL, headers=VALID))


def test_rate_limit_is_checked_before_authentication(client, mocker):
    verify = mocker.patch("app.core.auth.secrets.compare_digest", return_value=False)
    for _ in range(3):
        client.post(STANDINGS_URL, headers=WRONG)
    verify.reset_mock()

    assert_rate_limited(client.post(STANDINGS_URL, headers=WRONG))
    verify.assert_not_called()


def test_admin_route_limits_are_counted_per_route(client):
    for _ in range(3):
        client.post(STANDINGS_URL, headers=WRONG)

    assert client.post(MATCHES_URL, headers=WRONG).status_code == 403


def test_non_ascii_admin_token_returns_unauthorized(client):
    response = client.post(STANDINGS_URL, headers={"Authorization": "Bearer t\u00e9st".encode()})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
