from app import openapi_snapshot

REGENERATE = "run `python -m app.openapi_snapshot` from backend/ and review the diff"


def test_committed_openapi_snapshot_matches_the_app():
    assert openapi_snapshot.SNAPSHOT_PATH.exists(), f"Missing OpenAPI snapshot: {REGENERATE}"

    committed = openapi_snapshot.SNAPSHOT_PATH.read_text(encoding="utf-8")

    assert committed == openapi_snapshot.render_snapshot(), (
        f"docs/api/openapi.json is out of date with the backend schemas: {REGENERATE}"
    )


def test_snapshot_excludes_non_production_routes():
    paths = openapi_snapshot.build_snapshot()["paths"]

    assert "/api/v1/rate-limit" not in paths
    assert "/api/v1/tournaments" in paths


def test_build_snapshot_does_not_change_the_app_schema():
    openapi_snapshot.build_snapshot()

    assert "/api/v1/rate-limit" in openapi_snapshot.app.openapi()["paths"]
