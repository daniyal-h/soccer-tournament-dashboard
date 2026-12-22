"""Tests for render_deploy.py. Every request is mocked: no network calls, no deploys."""

import json
import urllib.parse

import pytest
import render_deploy as rd

SHA = "0123456789abcdef0123456789abcdef01234567"
OTHER_SHA = "fedcba9876543210fedcba9876543210fedcba98"
HOOK_KEY = "hook-secret-key-123"
HOOK = f"https://api.render.com/deploy/srv-abc123?key={HOOK_KEY}"
API_KEY = "rnd_api-secret-456"
BACKEND = "https://backend-secret-host.example.com"
GITHUB_TOKEN = "ghs_token-secret-789"
DEPLOY_ID = "dep-xyz789"
# Never printed: credentials, the backend host, and the Render service ID
SECRETS = (HOOK_KEY, API_KEY, "backend-secret-host", GITHUB_TOKEN, "srv-abc123")

DEPLOY_ENV = {
    "EXPECTED_SHA": SHA,
    "RENDER_DEPLOY_HOOK": HOOK,
    "RENDER_API_KEY": API_KEY,
    "RENDER_BACKEND_URL": BACKEND,
}
STAGING_ENV = {
    "EXPECTED_SHA": SHA,
    "GITHUB_REF": "refs/heads/main",
    "GITHUB_REPOSITORY": "owner/repo",
    "GITHUB_TOKEN": GITHUB_TOKEN,
    "GITHUB_API_URL": "https://api.github.com",
}


def response(status=200, body=None, headers=None):
    raw = b"" if body is None else json.dumps(body).encode()
    return rd.Response(status, raw, headers or {})


def deploy(status, commit=SHA, deploy_id=DEPLOY_ID):
    body = {"id": deploy_id, "status": status}
    if commit is not None:
        body["commit"] = {"id": commit}
    return response(200, body)


HOOK_OK = response(200, {"deploy": {"id": DEPLOY_ID}})
HEALTH_OK = response(200, {"status": "ok", "checks": {"database": "ok", "cache": "ok"}})


class FakeRuntime(rd.Runtime):
    """Serves queued responses per request kind and records calls; sleep advances a fake clock."""

    def __init__(self, **queues):
        self.queues = {kind: list(items) for kind, items in queues.items()}
        self.calls = []
        self.lines = []
        self.now = 0.0
        super().__init__(http=self._http, clock=lambda: self.now, sleep=self._sleep, log=self._log)

    def _sleep(self, seconds):
        assert seconds >= 0
        self.now += seconds

    def _log(self, line):
        self.lines.append(line)

    @staticmethod
    def kind(method, url):
        parts = urllib.parse.urlsplit(url)
        if method == "POST":
            return "hook"
        if parts.path.endswith("/api/v1/health"):
            return "health"
        if parts.netloc == "api.render.com":
            return "render"
        if parts.path.endswith("/jobs"):
            return "jobs"
        return "runs"

    def _http(self, method, url, headers):
        kind = self.kind(method, url)
        self.calls.append((kind, method, url, dict(headers)))
        queue = self.queues.get(kind)
        assert queue, f"unexpected {kind} request"
        item = queue[0] if len(queue) == 1 else queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def count(self, kind):
        return sum(1 for call in self.calls if call[0] == kind)

    @property
    def output(self):
        return "\n".join(self.lines)


def run(command, env, runtime):
    code = rd.main([command], env=env, runtime=runtime)
    for secret in SECRETS:
        assert secret not in runtime.output, "a secret was written to the output"
    return code


def deploy_runtime(**overrides):
    queues = {
        "hook": [HOOK_OK],
        "render": [deploy("build_in_progress"), deploy("update_in_progress"), deploy("live")],
        "health": [HEALTH_OK],
    }
    queues.update(overrides)
    return FakeRuntime(**queues)


# ── deploy: success path ─────────────────────────────────────────────────────


def test_deploy_succeeds_when_exact_commit_goes_live_and_health_is_ok():
    runtime = deploy_runtime()

    assert run("deploy", DEPLOY_ENV, runtime) == 0
    assert runtime.count("hook") == 1
    assert runtime.count("render") == 3
    assert "deploy: verified" in runtime.lines[-1]


def test_deploy_hook_is_called_with_exact_sha_and_original_key():
    runtime = deploy_runtime()

    run("deploy", DEPLOY_ENV, runtime)

    _, method, url, _ = runtime.calls[0]
    parts = urllib.parse.urlsplit(url)
    assert method == "POST"
    assert (parts.scheme, parts.netloc, parts.path) == (
        "https",
        "api.render.com",
        "/deploy/srv-abc123",
    )
    assert urllib.parse.parse_qs(parts.query) == {"key": [HOOK_KEY], "ref": [SHA]}


def test_deploy_polls_render_api_for_the_returned_deploy_with_bearer_key():
    runtime = deploy_runtime()

    run("deploy", DEPLOY_ENV, runtime)

    _, method, url, headers = next(call for call in runtime.calls if call[0] == "render")
    assert method == "GET"
    assert url == f"https://api.render.com/v1/services/srv-abc123/deploys/{DEPLOY_ID}"
    assert headers["Authorization"] == f"Bearer {API_KEY}"


def test_deploy_accepts_deploy_wrapped_in_deploy_key():
    wrapped = response(200, {"deploy": {"id": DEPLOY_ID, "status": "live", "commit": {"id": SHA}}})
    runtime = deploy_runtime(render=[wrapped])

    assert run("deploy", DEPLOY_ENV, runtime) == 0


def test_deploy_waits_for_health_to_become_ok():
    starting = response(200, {"status": "error"})
    runtime = deploy_runtime(health=[rd.TransportError(), starting, HEALTH_OK])

    assert run("deploy", DEPLOY_ENV, runtime) == 0
    assert runtime.count("health") == 3


# ── deploy: hook responses ───────────────────────────────────────────────────


def test_deploy_fails_closed_on_hook_202_without_polling():
    runtime = deploy_runtime(hook=[response(202)])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "202" in runtime.output
    assert runtime.count("render") == 0


def test_deploy_fails_closed_on_hook_202_even_with_deploy_id():
    runtime = deploy_runtime(hook=[response(202, {"deploy": {"id": DEPLOY_ID}})])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert runtime.count("render") == 0


@pytest.mark.parametrize(
    "hook_response",
    [
        response(200),
        response(200, {"deploy": {}}),
        response(200, {"unexpected": True}),
        response(201, {"deploy": {"id": DEPLOY_ID}}),
        rd.Response(200, b"not json"),
    ],
)
def test_deploy_fails_closed_on_success_without_deploy_id(hook_response):
    runtime = deploy_runtime(hook=[hook_response])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "without a deploy ID" in runtime.output
    assert runtime.count("render") == 0


def test_deploy_rejects_malformed_deploy_id():
    runtime = deploy_runtime(hook=[response(200, {"deploy": {"id": "../../etc"}})])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "unrecognised deploy ID" in runtime.output


@pytest.mark.parametrize("status", [400, 401, 404, 405, 409, 500, 503])
def test_deploy_fails_on_hook_error_status_without_retrying(status):
    runtime = deploy_runtime(hook=[response(status)])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert f"HTTP {status}" in runtime.output
    assert runtime.count("hook") == 1


def test_deploy_never_retries_hook_after_transport_error():
    runtime = deploy_runtime(hook=[rd.TransportError()])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert runtime.count("hook") == 1
    assert "check the Render dashboard" in runtime.output


# ── deploy: deploy status handling ───────────────────────────────────────────


@pytest.mark.parametrize("status", sorted(rd.FAILED))
def test_deploy_fails_on_failed_status(status):
    runtime = deploy_runtime(render=[deploy("build_in_progress"), deploy(status)])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert f"failed with status {status}" in runtime.output
    assert runtime.count("health") == 0


@pytest.mark.parametrize("status", sorted(rd.STOPPED))
def test_deploy_fails_on_cancelled_or_superseded_status(status):
    runtime = deploy_runtime(render=[deploy(status)])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "cancelled or superseded" in runtime.output


@pytest.mark.parametrize("status", ["unknown_state", None, 42])
def test_deploy_fails_on_unexpected_status(status):
    runtime = deploy_runtime(render=[deploy(status)])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "unexpected status" in runtime.output


@pytest.mark.parametrize("status", sorted(rd.IN_PROGRESS))
def test_deploy_keeps_polling_in_progress_statuses(status):
    runtime = deploy_runtime(render=[deploy(status), deploy("live")])

    assert run("deploy", DEPLOY_ENV, runtime) == 0


def test_deploy_times_out_when_never_live():
    runtime = deploy_runtime(render=[deploy("build_in_progress")])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "did not go live in time" in runtime.output
    assert runtime.now <= rd.DEPLOY_TIMEOUT_SECONDS + rd.POLL_INTERVAL_SECONDS


def test_deploy_fails_on_commit_mismatch():
    runtime = deploy_runtime(render=[deploy("live", commit=OTHER_SHA)])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "expected" in runtime.output
    assert runtime.count("health") == 0


def test_deploy_fails_early_on_commit_mismatch_while_building():
    runtime = deploy_runtime(render=[deploy("build_in_progress", commit=OTHER_SHA)])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert runtime.count("render") == 1


def test_deploy_fails_closed_on_short_commit_sha():
    runtime = deploy_runtime(render=[deploy("live", commit=SHA[:7])])

    assert run("deploy", DEPLOY_ENV, runtime) == 1


def test_deploy_fails_when_live_deploy_reports_no_commit():
    runtime = deploy_runtime(render=[deploy("live", commit=None)])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "no commit SHA" in runtime.output


def test_deploy_fails_when_api_returns_a_different_deploy():
    runtime = deploy_runtime(render=[deploy("live", deploy_id="dep-other")])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "different deploy" in runtime.output


def test_deploy_fails_on_unreadable_deploy_body():
    runtime = deploy_runtime(render=[rd.Response(200, b"<html>")])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "unreadable deploy" in runtime.output


# ── deploy: Render API errors and retries ───────────────────────────────────


def test_deploy_reports_rejected_api_key():
    runtime = deploy_runtime(render=[response(401)])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "rejected RENDER_API_KEY" in runtime.output


def test_deploy_reports_insufficient_key_scope():
    runtime = deploy_runtime(render=[response(403, {"code": "insufficient_token_scope"})])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "insufficient_token_scope" in runtime.output
    assert "Deployment information: Read" in runtime.output


@pytest.mark.parametrize("status", [404, 400])
def test_deploy_fails_on_other_api_client_errors(status):
    runtime = deploy_runtime(render=[response(status)])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert f"HTTP {status}" in runtime.output


def test_deploy_retries_transient_api_errors():
    runtime = deploy_runtime(
        render=[rd.TransportError(), response(502), response(503), deploy("live")]
    )

    assert run("deploy", DEPLOY_ENV, runtime) == 0
    assert runtime.count("render") == 4


def test_deploy_honours_retry_after_on_rate_limit():
    runtime = deploy_runtime(render=[response(429, headers={"Retry-After": "7"}), deploy("live")])

    assert run("deploy", DEPLOY_ENV, runtime) == 0
    assert runtime.now == 7


def test_deploy_caps_retry_after():
    runtime = deploy_runtime(
        render=[response(429, headers={"retry-after": "100000"}), deploy("live")]
    )

    assert run("deploy", DEPLOY_ENV, runtime) == 0
    assert runtime.now == rd.MAX_RETRY_AFTER_SECONDS


def test_deploy_times_out_when_api_keeps_failing():
    runtime = deploy_runtime(render=[response(503)])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "timed out" in runtime.output
    assert runtime.now <= rd.DEPLOY_TIMEOUT_SECONDS + rd.POLL_INTERVAL_SECONDS


# ── deploy: health check ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "health",
    [
        response(200, {"status": "error"}),
        response(200, {"status": "degraded"}),
        response(200),
        response(503, {"status": "ok"}),
        rd.Response(200, b"ok"),
        rd.TransportError(),
    ],
)
def test_deploy_fails_when_health_never_reports_ok(health):
    runtime = deploy_runtime(health=[health])

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "did not report status ok" in runtime.output


def test_deploy_checks_health_on_backend_url():
    runtime = deploy_runtime()

    run("deploy", DEPLOY_ENV, runtime)

    _, method, url, _ = next(call for call in runtime.calls if call[0] == "health")
    assert (method, url) == ("GET", f"{BACKEND}/api/v1/health")


def test_deploy_strips_trailing_slash_from_backend_url():
    runtime = deploy_runtime()

    run("deploy", {**DEPLOY_ENV, "RENDER_BACKEND_URL": f"{BACKEND}/"}, runtime)

    health_url = next(call[2] for call in runtime.calls if call[0] == "health")
    assert health_url == f"{BACKEND}/api/v1/health"


# ── deploy: input validation (no requests are sent) ─────────────────────────


@pytest.mark.parametrize(
    "overrides",
    [
        {"EXPECTED_SHA": ""},
        {"EXPECTED_SHA": SHA[:7]},
        {"EXPECTED_SHA": SHA.upper()},
        {"RENDER_DEPLOY_HOOK": ""},
        {"RENDER_DEPLOY_HOOK": HOOK.replace("https://", "http://")},
        {"RENDER_DEPLOY_HOOK": HOOK.replace("api.render.com", "api.render.com.evil.example")},
        {"RENDER_DEPLOY_HOOK": HOOK.replace("api.render.com", "evil.example")},
        {"RENDER_DEPLOY_HOOK": HOOK.replace("api.render.com", "api.render.com:8443")},
        {"RENDER_DEPLOY_HOOK": HOOK.replace("https://", "https://user@")},
        {"RENDER_DEPLOY_HOOK": HOOK.replace("/deploy/srv-abc123", "/deploy/abc123")},
        {"RENDER_DEPLOY_HOOK": HOOK.replace("/deploy/", "/v1/deploy/")},
        {"RENDER_DEPLOY_HOOK": "https://api.render.com/deploy/srv-abc123"},
        {"RENDER_DEPLOY_HOOK": f"{HOOK}&ref=main"},
        {"RENDER_DEPLOY_HOOK": f"{HOOK}&imgURL=docker.io/x"},
        {"RENDER_DEPLOY_HOOK": "https://[invalid"},
        {"RENDER_API_KEY": ""},
        {"RENDER_BACKEND_URL": ""},
        {"RENDER_BACKEND_URL": "http://backend-secret-host.example.com"},
        {"RENDER_BACKEND_URL": "backend-secret-host.example.com"},
        {"RENDER_BACKEND_URL": f"{BACKEND}?x=1"},
        {"RENDER_BACKEND_URL": "https://user:pw@backend-secret-host.example.com"},
    ],
)
def test_deploy_rejects_invalid_inputs_before_any_request(overrides):
    runtime = deploy_runtime()

    assert run("deploy", {**DEPLOY_ENV, **overrides}, runtime) == 1
    assert runtime.calls == []


def test_deploy_reports_missing_variable_by_name_only():
    runtime = deploy_runtime()
    env = {key: value for key, value in DEPLOY_ENV.items() if key != "RENDER_API_KEY"}

    assert run("deploy", env, runtime) == 1
    assert "RENDER_API_KEY is not set" in runtime.output


def test_unexpected_exception_reports_type_only():
    def explode(method, url, headers):
        raise RuntimeError(f"boom {url} {headers}")

    runtime = deploy_runtime()
    runtime.http = explode

    assert run("deploy", DEPLOY_ENV, runtime) == 1
    assert "unexpected internal error (RuntimeError)" in runtime.output


# ── verify-staging ───────────────────────────────────────────────────────────


def workflow_run(run_id=101, **overrides):
    run_data = {
        "id": run_id,
        "path": ".github/workflows/cd.yml",
        "event": "push",
        "head_branch": "main",
        "head_sha": SHA,
        "conclusion": "success",
    }
    run_data.update(overrides)
    return run_data


def runs(*items):
    return response(200, {"total_count": len(items), "workflow_runs": list(items)})


def jobs(*items):
    return response(200, {"total_count": len(items), "jobs": list(items)})


STAGING_OK = {"name": "Deploy backend to Render (staging)", "conclusion": "success"}
PRODUCTION_SKIPPED = {"name": "Deploy backend to Render (production)", "conclusion": "skipped"}


def test_verify_staging_passes_for_successful_staging_job():
    runtime = FakeRuntime(runs=[runs(workflow_run())], jobs=[jobs(STAGING_OK, PRODUCTION_SKIPPED)])

    assert run("verify-staging", STAGING_ENV, runtime) == 0
    assert "verified on staging in CD run 101" in runtime.output


def test_verify_staging_queries_cd_workflow_with_exact_filters():
    runtime = FakeRuntime(runs=[runs(workflow_run())], jobs=[jobs(STAGING_OK)])

    run("verify-staging", STAGING_ENV, runtime)

    _, method, url, headers = runtime.calls[0]
    parts = urllib.parse.urlsplit(url)
    assert method == "GET"
    assert parts.netloc == "api.github.com"
    assert parts.path == "/repos/owner/repo/actions/workflows/cd.yml/runs"
    query = urllib.parse.parse_qs(parts.query)
    assert query["event"] == ["push"]
    assert query["branch"] == ["main"]
    assert query["head_sha"] == [SHA]
    assert query["status"] == ["success"]
    assert headers["Authorization"] == f"Bearer {GITHUB_TOKEN}"
    assert runtime.calls[1][2].startswith(
        "https://api.github.com/repos/owner/repo/actions/runs/101/jobs"
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"path": ".github/workflows/ci.yml"},
        {"event": "workflow_dispatch"},
        {"head_branch": "feature"},
        {"head_sha": OTHER_SHA},
        {"conclusion": "failure"},
        {"conclusion": None},
        {"id": "101"},
    ],
)
def test_verify_staging_ignores_runs_that_do_not_match(overrides):
    runtime = FakeRuntime(runs=[runs(workflow_run(**overrides))], jobs=[jobs(STAGING_OK)])

    assert run("verify-staging", STAGING_ENV, runtime) == 1
    assert "no successful staging deploy" in runtime.output
    assert runtime.count("jobs") == 0


@pytest.mark.parametrize(
    "job_list",
    [
        [],
        [PRODUCTION_SKIPPED],
        [{"name": "Deploy backend to Render (staging)", "conclusion": "failure"}],
        [{"name": "Deploy backend to Render (staging)", "conclusion": "skipped"}],
        [{"name": "Deploy backend to Render", "conclusion": "success"}],
    ],
)
def test_verify_staging_requires_successful_staging_job(job_list):
    runtime = FakeRuntime(runs=[runs(workflow_run())], jobs=[jobs(*job_list)])

    assert run("verify-staging", STAGING_ENV, runtime) == 1
    assert "no successful staging deploy" in runtime.output


def test_verify_staging_checks_every_candidate_run():
    runtime = FakeRuntime(
        runs=[runs(workflow_run(201), workflow_run(202))],
        jobs=[jobs(PRODUCTION_SKIPPED), jobs(STAGING_OK)],
    )

    assert run("verify-staging", STAGING_ENV, runtime) == 0
    assert "CD run 202" in runtime.output


def test_verify_staging_fails_with_no_runs():
    runtime = FakeRuntime(runs=[runs()])

    assert run("verify-staging", STAGING_ENV, runtime) == 1


@pytest.mark.parametrize("ref", ["refs/heads/feature", "refs/tags/v1", "", None])
def test_verify_staging_requires_main_ref_before_any_request(ref):
    env = (
        {**STAGING_ENV, "GITHUB_REF": ref}
        if ref is not None
        else {key: value for key, value in STAGING_ENV.items() if key != "GITHUB_REF"}
    )
    runtime = FakeRuntime()

    assert run("verify-staging", env, runtime) == 1
    assert "must run from main" in runtime.output
    assert runtime.calls == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"GITHUB_API_URL": "http://api.github.com"},
        {"GITHUB_REPOSITORY": "owner/repo/../x"},
        {"GITHUB_REPOSITORY": ""},
        {"GITHUB_TOKEN": ""},
        {"EXPECTED_SHA": "main"},
    ],
)
def test_verify_staging_rejects_invalid_inputs_before_any_request(overrides):
    runtime = FakeRuntime()

    assert run("verify-staging", {**STAGING_ENV, **overrides}, runtime) == 1
    assert runtime.calls == []


@pytest.mark.parametrize("status", [401, 403])
def test_verify_staging_reports_missing_permission(status):
    runtime = FakeRuntime(runs=[response(status)])

    assert run("verify-staging", STAGING_ENV, runtime) == 1
    assert "actions: read" in runtime.output


def test_verify_staging_fails_on_unreadable_response():
    runtime = FakeRuntime(runs=[response(200, {"workflow_runs": "nope"})])

    assert run("verify-staging", STAGING_ENV, runtime) == 1
    assert "unreadable" in runtime.output


def test_verify_staging_retries_transient_errors_then_times_out():
    runtime = FakeRuntime(runs=[response(500)])

    assert run("verify-staging", STAGING_ENV, runtime) == 1
    assert "timed out" in runtime.output
    assert runtime.now <= rd.GITHUB_TIMEOUT_SECONDS + rd.POLL_INTERVAL_SECONDS


def test_verify_staging_defaults_to_public_github_api():
    env = {key: value for key, value in STAGING_ENV.items() if key != "GITHUB_API_URL"}
    runtime = FakeRuntime(runs=[runs(workflow_run())], jobs=[jobs(STAGING_OK)])

    assert run("verify-staging", env, runtime) == 0
    assert runtime.calls[0][2].startswith("https://api.github.com/")


# ── Real HTTP helper (no network) ───────────────────────────────────────────


def test_urllib_http_hides_url_in_transport_errors(monkeypatch):
    def fail(request, timeout):
        raise OSError(f"cannot reach {request.full_url}")

    monkeypatch.setattr(rd._OPENER, "open", fail)

    with pytest.raises(rd.TransportError) as error:
        rd.urllib_http("GET", HOOK, {})

    assert str(error.value) == ""
    assert error.value.__cause__ is None
    assert error.value.__suppress_context__


def test_urllib_http_uses_explicit_timeout(monkeypatch):
    seen = {}

    class FakeResponse:
        status = 200
        headers = {}

        def read(self):
            return b"{}"

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_open(request, timeout):
        seen["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(rd._OPENER, "open", fake_open)

    assert rd.urllib_http("GET", "https://example.com", {}).status == 200
    assert seen["timeout"] == rd.REQUEST_TIMEOUT_SECONDS


def test_urllib_http_does_not_follow_redirects():
    handler = rd._NoRedirect()

    assert handler.redirect_request(None, None, 302, "Found", {}, "https://elsewhere") is None


def test_urllib_http_returns_http_errors_as_responses(monkeypatch):
    import io
    import urllib.error

    def fail(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url, 404, "Not Found", {"X-Test": "1"}, io.BytesIO(b'{"a": 1}')
        )

    monkeypatch.setattr(rd._OPENER, "open", fail)

    result = rd.urllib_http("GET", "https://example.com", {})

    assert (result.status, result.json()) == (404, {"a": 1})


# ── Additional edge cases ────────────────────────────────────────────────────


def test_deploy_rejects_backend_url_with_invalid_port():
    runtime = deploy_runtime()

    env = {**DEPLOY_ENV, "RENDER_BACKEND_URL": "https://backend-secret-host.example.com:99999"}

    assert run("deploy", env, runtime) == 1
    assert "RENDER_BACKEND_URL is not a valid URL" in runtime.output
    assert runtime.calls == []


@pytest.mark.parametrize("headers", [{"Retry-After": "soon"}, {}])
def test_deploy_uses_poll_interval_without_numeric_retry_after(headers):
    runtime = deploy_runtime(render=[response(429, headers=headers), deploy("live")])

    assert run("deploy", DEPLOY_ENV, runtime) == 0
    assert runtime.now == rd.POLL_INTERVAL_SECONDS


def test_verify_staging_fails_on_unreadable_jobs():
    runtime = FakeRuntime(runs=[runs(workflow_run())], jobs=[response(200, {"jobs": None})])

    assert run("verify-staging", STAGING_ENV, runtime) == 1
    assert "unreadable list of jobs" in runtime.output


@pytest.mark.parametrize("reply", [response(404), response(200, ["not", "a", "dict"])])
def test_verify_staging_fails_on_unexpected_github_reply(reply):
    runtime = FakeRuntime(runs=[reply])

    assert run("verify-staging", STAGING_ENV, runtime) == 1
    assert "GitHub API returned" in runtime.output


def test_default_log_flushes_each_line(monkeypatch):
    calls = []
    monkeypatch.setattr(
        rd, "print", lambda *args, **kwargs: calls.append((args, kwargs)), raising=False
    )

    rd.Runtime().log("progress")

    assert calls == [(("progress",), {"flush": True})]
