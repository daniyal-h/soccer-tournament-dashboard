# skip health endpoint logging
def test_health_endpoint_is_not_logged(client, mocker):
    logger_info = mocker.patch("app.middleware.logging.logger.info")

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    logger_info.assert_not_called()


def test_health_endpoint_does_not_get_request_id_header(client):
    response = client.get("/api/v1/health")

    assert "X-Request-ID" not in response.headers


def test_request_logging_middleware_adds_request_id(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "X-Request-ID" in response.headers


def test_request_logging_sets_same_request_id_in_log_and_header(client, mocker):
    logger_info = mocker.patch("app.middleware.logging.logger.info")

    response = client.get("/")

    _, kwargs = logger_info.call_args

    assert response.headers["X-Request-ID"] == kwargs["request_id"]
    assert kwargs["duration_ms"] >= 0


def test_request_logging_logs_request(client, mocker):
    logger_info = mocker.patch("app.middleware.logging.logger.info")

    response = client.get("/")

    assert response.status_code == 200

    logger_info.assert_called_once()

    _, kwargs = logger_info.call_args

    assert kwargs["method"] == "GET"
    assert kwargs["path"] == "/"
    assert kwargs["status_code"] == 200
    assert "request_id" in kwargs


# TEMPORARY (#186): proxy header logging used for the staging investigation
PROXY_HEADERS = {
    "X-Forwarded-For": "198.51.100.7, 203.0.113.9",
    "CF-Connecting-IP": "198.51.100.7",
    "True-Client-IP": "198.51.100.7",
    "X-Real-IP": "203.0.113.9",
    "Forwarded": "for=198.51.100.7",
}
PROXY_FIELDS = (
    "client_host",
    "x_forwarded_for",
    "cf_connecting_ip",
    "true_client_ip",
    "x_real_ip",
    "forwarded",
)


def test_request_logging_logs_proxy_headers_outside_production(client, mocker):
    mocker.patch("app.middleware.logging.settings.ENVIRONMENT", "staging")
    logger_info = mocker.patch("app.middleware.logging.logger.info")

    client.get("/", headers=PROXY_HEADERS)

    _, kwargs = logger_info.call_args

    assert kwargs["client_host"] == "testclient"
    assert kwargs["x_forwarded_for"] == "198.51.100.7, 203.0.113.9"
    assert kwargs["cf_connecting_ip"] == "198.51.100.7"
    assert kwargs["true_client_ip"] == "198.51.100.7"
    assert kwargs["x_real_ip"] == "203.0.113.9"
    assert kwargs["forwarded"] == "for=198.51.100.7"


def test_request_logging_logs_missing_proxy_headers_as_none(client, mocker):
    mocker.patch("app.middleware.logging.settings.ENVIRONMENT", "staging")
    logger_info = mocker.patch("app.middleware.logging.logger.info")

    client.get("/")

    _, kwargs = logger_info.call_args

    assert kwargs["x_forwarded_for"] is None
    assert kwargs["cf_connecting_ip"] is None


def test_request_logging_omits_proxy_headers_in_production(client, mocker):
    mocker.patch("app.middleware.logging.settings.ENVIRONMENT", "production")
    logger_info = mocker.patch("app.middleware.logging.logger.info")

    client.get("/", headers=PROXY_HEADERS)

    _, kwargs = logger_info.call_args

    for field in PROXY_FIELDS:
        assert field not in kwargs
