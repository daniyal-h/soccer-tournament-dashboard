from unittest.mock import Mock

import pytest

from app.middleware.rate_limit import get_client_ip

RATE_LIMIT_URL = "/api/v1/rate-limit"


def make_request(headers: dict[str, str]) -> Mock:
    request = Mock()
    request.headers = headers
    request.client.host = "10.0.0.1"
    return request


def exhaust_limit(client, headers: dict[str, str]) -> None:
    for _ in range(5):
        assert client.get(RATE_LIMIT_URL, headers=headers).status_code == 200


def test_rate_limit(client, app):
    app.state.limiter.reset()

    for _ in range(5):
        assert client.get("/api/v1/rate-limit").status_code == 200

    response = client.get("/api/v1/rate-limit")

    assert response.status_code == 429


def test_get_client_ip_uses_cf_connecting_ip():
    request = make_request({"CF-Connecting-IP": "198.51.100.7"})

    assert get_client_ip(request) == "198.51.100.7"


# replaces the old test that trusted the first X-Forwarded-For value (#186):
# that value is client-supplied, and Render keeps it at the start of the header
def test_get_client_ip_ignores_forged_forwarded_for():
    request = make_request(
        {
            "CF-Connecting-IP": "198.51.100.7",
            "X-Forwarded-For": "203.0.113.9, 198.51.100.7, 104.16.0.1, 10.0.0.1",
        }
    )

    assert get_client_ip(request) == "198.51.100.7"


@pytest.mark.parametrize(
    "header",
    ["X-Forwarded-For", "True-Client-IP", "X-Real-IP", "Forwarded"],
)
def test_get_client_ip_ignores_other_client_headers(header):
    request = make_request({header: "203.0.113.9"})

    assert get_client_ip(request) == "10.0.0.1"


def test_get_client_ip_falls_back_to_request_client():
    request = Mock()
    request.headers = {}
    request.client.host = "127.0.0.1"

    assert get_client_ip(request) == "127.0.0.1"


@pytest.mark.parametrize(
    "value",
    ["", "   ", "not-an-ip", "198.51.100.7, 203.0.113.9", "198.51.100.256", "2001:db8::/64"],
)
def test_get_client_ip_falls_back_when_cf_connecting_ip_is_invalid(value):
    request = make_request({"CF-Connecting-IP": value})

    assert get_client_ip(request) == "10.0.0.1"


def test_get_client_ip_strips_surrounding_whitespace():
    request = make_request({"CF-Connecting-IP": " 198.51.100.7 "})

    assert get_client_ip(request) == "198.51.100.7"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
        ("2001:db8:1:2::ffff", "2001:db8:1:2::/64"),
        ("2001:DB8:1:2::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
    ],
)
def test_get_client_ip_groups_ipv6_clients_by_64_prefix(value, expected):
    request = make_request({"CF-Connecting-IP": value})

    assert get_client_ip(request) == expected


def test_get_client_ip_unwraps_ipv4_mapped_ipv6():
    request = make_request({"CF-Connecting-IP": "::ffff:198.51.100.7"})

    assert get_client_ip(request) == "198.51.100.7"


def test_forged_forwarded_for_does_not_give_a_new_bucket(client):
    exhaust_limit(client, {"CF-Connecting-IP": "198.51.100.7"})

    response = client.get(
        RATE_LIMIT_URL,
        headers={"CF-Connecting-IP": "198.51.100.7", "X-Forwarded-For": "203.0.113.9"},
    )

    assert response.status_code == 429


def test_separate_clients_behind_the_proxy_get_separate_buckets(client):
    exhaust_limit(client, {"CF-Connecting-IP": "198.51.100.7"})

    response = client.get(RATE_LIMIT_URL, headers={"CF-Connecting-IP": "198.51.100.8"})

    assert response.status_code == 200


def test_ipv6_addresses_in_the_same_64_share_a_bucket(client):
    exhaust_limit(client, {"CF-Connecting-IP": "2001:db8:1:2::1"})

    response = client.get(RATE_LIMIT_URL, headers={"CF-Connecting-IP": "2001:db8:1:2::2"})

    assert response.status_code == 429


def test_ipv6_addresses_in_different_64s_get_separate_buckets(client):
    exhaust_limit(client, {"CF-Connecting-IP": "2001:db8:1:2::1"})

    response = client.get(RATE_LIMIT_URL, headers={"CF-Connecting-IP": "2001:db8:1:3::1"})

    assert response.status_code == 200
