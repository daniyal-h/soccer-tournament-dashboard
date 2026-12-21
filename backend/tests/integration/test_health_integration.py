from sqlalchemy import text

HEALTH_URL = "/api/v1/health"


def test_health_reports_ok_against_real_database(client):
    response = client.get(HEALTH_URL)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"] == {"database": "ok", "cache": "ok"}


def test_health_reports_cache_error_when_cache_table_is_missing(client, db_session):
    # Dropped inside the test transaction, which the db_session fixture rolls back
    db_session.execute(text("DROP TABLE cache_entries"))

    response = client.get(HEALTH_URL)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "error"
    assert body["checks"] == {"database": "ok", "cache": "error"}
