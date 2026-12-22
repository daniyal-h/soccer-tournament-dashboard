"""Trigger and verify Render backend deploys for the CD workflow.

Subcommands:

deploy
    Calls the Render deploy hook once for the exact commit in EXPECTED_SHA, then
    polls the Render API until that deploy is live. It checks that the live deploy
    is for EXPECTED_SHA and that the backend health check reports status "ok".
    Environment: RENDER_DEPLOY_HOOK, RENDER_API_KEY, RENDER_BACKEND_URL, EXPECTED_SHA.

verify-staging
    Production precondition. Succeeds only if a successful push run of cd.yml on
    main, for EXPECTED_SHA, includes a successful staging deploy job.
    Environment: GITHUB_TOKEN, GITHUB_REPOSITORY, GITHUB_REF, GITHUB_API_URL, EXPECTED_SHA.

Uses the standard library only. Output never includes URLs, query strings,
headers, tokens or raw exception text, because the hook URL and the backend URL
are secrets. The deploy hook POST is sent at most once and never retried.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

RENDER_API_URL = "https://api.render.com/v1"
RENDER_HOOK_HOST = "api.render.com"
HEALTH_PATH = "/api/v1/health"

CD_WORKFLOW_FILE = "cd.yml"
CD_WORKFLOW_PATH = ".github/workflows/cd.yml"
STAGING_JOB_NAME = "Deploy backend to Render (staging)"
MAIN_BRANCH = "main"

REQUEST_TIMEOUT_SECONDS = 20
DEPLOY_TIMEOUT_SECONDS = 25 * 60
HEALTH_TIMEOUT_SECONDS = 3 * 60
GITHUB_TIMEOUT_SECONDS = 60
POLL_INTERVAL_SECONDS = 15
HEALTH_INTERVAL_SECONDS = 10
MAX_RETRY_AFTER_SECONDS = 60

# Render deploy statuses: https://api-docs.render.com/reference/retrieve-deploy
LIVE = "live"
IN_PROGRESS = frozenset(
    {"created", "queued", "build_in_progress", "update_in_progress", "pre_deploy_in_progress"}
)
FAILED = frozenset({"build_failed", "update_failed", "pre_deploy_failed"})
STOPPED = frozenset({"canceled", "deactivated"})

SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")
HOOK_PATH_PATTERN = re.compile(r"^/deploy/(srv-[a-z0-9]+)$")
DEPLOY_ID_PATTERN = re.compile(r"^dep-[a-z0-9]+$")
REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class DeployError(Exception):
    """A verification failure. The message must never contain secrets."""


class TransportError(Exception):
    """A request that got no HTTP response (network error or timeout)."""


@dataclass
class Response:
    status: int
    body: bytes = b""
    headers: Mapping[str, str] = field(default_factory=dict)

    def json(self) -> object:
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return None


HttpFunc = Callable[[str, str, Mapping[str, str]], Response]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    # Never follow redirects, so credentials are not sent to another host
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def urllib_http(method: str, url: str, headers: Mapping[str, str]) -> Response:
    """Send one request with an explicit timeout. Raises TransportError without details."""
    request = urllib.request.Request(url, method=method, headers=dict(headers))
    try:
        with _OPENER.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return Response(response.status, response.read(), dict(response.headers))
    except urllib.error.HTTPError as error:
        body = error.read() if error.fp else b""
        return Response(error.code, body, dict(error.headers or {}))
    except Exception:
        # Exception text can contain the URL; report the failure without it
        raise TransportError() from None


@dataclass
class Runtime:
    http: HttpFunc = urllib_http
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    # Flush each line so progress shows in the Actions log while the job runs
    log: Callable[[str], None] = field(default=lambda line: print(line, flush=True))


# ── Input validation ─────────────────────────────────────────────────────────


def require_env(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise DeployError(f"{name} is not set")
    return value


def validate_sha(sha: str) -> str:
    if not SHA_PATTERN.match(sha):
        raise DeployError("EXPECTED_SHA must be a full 40-character lowercase commit SHA")
    return sha


def parse_hook_url(hook_url: str, sha: str) -> tuple[str, str]:
    """Return the service ID and the hook URL with ref=<sha> added."""
    try:
        parts = urllib.parse.urlsplit(hook_url)
        hostname = parts.hostname
        port = parts.port
    except ValueError:
        raise DeployError("RENDER_DEPLOY_HOOK is not a valid URL") from None

    if parts.scheme != "https":
        raise DeployError("RENDER_DEPLOY_HOOK must use https")
    if hostname != RENDER_HOOK_HOST or port not in (None, 443) or parts.username:
        raise DeployError(f"RENDER_DEPLOY_HOOK host must be {RENDER_HOOK_HOST}")
    match = HOOK_PATH_PATTERN.match(parts.path)
    if not match:
        raise DeployError("RENDER_DEPLOY_HOOK path must be /deploy/srv-<service id>")

    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    names = [name for name, _ in query]
    if "key" not in names:
        raise DeployError("RENDER_DEPLOY_HOOK has no key parameter")
    if any(name in ("ref", "imgURL") for name in names):
        raise DeployError("RENDER_DEPLOY_HOOK must not already contain ref or imgURL")

    query.append(("ref", sha))
    url = urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(query), "")
    )
    return match.group(1), url


def validate_https_base_url(value: str, name: str) -> str:
    try:
        parts = urllib.parse.urlsplit(value)
        hostname = parts.hostname
        _ = parts.port  # raises ValueError on an invalid port
    except ValueError:
        raise DeployError(f"{name} is not a valid URL") from None
    if parts.scheme != "https" or not hostname:
        raise DeployError(f"{name} must be an https URL")
    if parts.query or parts.fragment or parts.username:
        raise DeployError(f"{name} must not contain credentials, a query or a fragment")
    return value.rstrip("/")


# ── Read-only requests with retries ─────────────────────────────────────────


def get_with_retry(
    runtime: Runtime,
    url: str,
    headers: Mapping[str, str],
    deadline: float,
    what: str,
) -> Response:
    """GET until a non-transient response arrives or the deadline passes.

    Transient: no response, HTTP 429 (honouring Retry-After) and HTTP 5xx.
    Only used for read-only requests.
    """
    while True:
        wait: float = POLL_INTERVAL_SECONDS
        try:
            response = runtime.http("GET", url, headers)
        except TransportError:
            runtime.log(f"{what}: no response, retrying")
        else:
            if response.status == 429:
                wait = _retry_after(response.headers)
                runtime.log(f"{what}: rate limited, retrying in {wait:.0f}s")
            elif response.status >= 500:
                runtime.log(f"{what}: HTTP {response.status}, retrying")
            else:
                return response

        remaining = deadline - runtime.clock()
        if remaining <= 0:
            raise DeployError(f"{what}: timed out waiting for a usable response")
        runtime.sleep(min(wait, remaining))


def _retry_after(headers: Mapping[str, str]) -> float:
    for name, value in headers.items():
        if name.lower() == "retry-after":
            try:
                return max(1.0, min(float(value), MAX_RETRY_AFTER_SECONDS))
            except ValueError:
                break
    return POLL_INTERVAL_SECONDS


# ── deploy ──────────────────────────────────────────────────────────────────


HOOK_ERRORS = {
    400: "the service may not deploy from Git, or the request was rejected",
    401: "the hook key is missing",
    404: "the service, hook key or commit was not found",
    405: "the request method was rejected",
    409: "the service is suspended or cannot be deployed",
}


def trigger_deploy(runtime: Runtime, hook_url: str) -> str:
    """POST the deploy hook exactly once and return the new deploy ID."""
    try:
        response = runtime.http("POST", hook_url, {"Accept": "application/json"})
    except TransportError:
        raise DeployError(
            "deploy hook request got no response. A deploy may or may not have started: "
            "check the Render dashboard before re-running"
        ) from None

    if response.status == 202:
        raise DeployError(
            "deploy hook returned 202: another deploy is in progress, so this commit's deploy "
            "was queued without an ID to verify. Wait for it to finish, then re-run"
        )
    if not 200 <= response.status < 300:
        reason = HOOK_ERRORS.get(response.status, "unexpected response")
        raise DeployError(f"deploy hook returned HTTP {response.status}: {reason}")

    body = response.json()
    deploy = body.get("deploy") if isinstance(body, dict) else None
    deploy_id = deploy.get("id") if isinstance(deploy, dict) else None
    if response.status != 200 or not isinstance(deploy_id, str):
        raise DeployError(
            f"deploy hook returned HTTP {response.status} without a deploy ID, "
            "so the deploy cannot be verified"
        )
    if not DEPLOY_ID_PATTERN.match(deploy_id):
        raise DeployError("deploy hook returned an unrecognised deploy ID")
    return deploy_id


def wait_for_live(
    runtime: Runtime, service_id: str, deploy_id: str, api_key: str, sha: str, deadline: float
) -> None:
    url = f"{RENDER_API_URL}/services/{service_id}/deploys/{deploy_id}"
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    last_status = None

    while True:
        response = get_with_retry(runtime, url, headers, deadline, "Render deploy status")
        if response.status == 401:
            raise DeployError("Render API rejected RENDER_API_KEY (HTTP 401)")
        if response.status == 403:
            body = response.json()
            code = body.get("code") if isinstance(body, dict) else None
            detail = " (insufficient_token_scope)" if code == "insufficient_token_scope" else ""
            raise DeployError(
                f"Render API key lacks permission to read deploys (HTTP 403){detail}. "
                "It needs Deploys > Deployment information: Read"
            )
        if response.status == 404:
            raise DeployError(f"Render deploy {deploy_id} was not found (HTTP 404)")
        if response.status != 200:
            raise DeployError(f"Render API returned HTTP {response.status} for the deploy")

        deploy = _deploy_from(response)
        if deploy.get("id") != deploy_id:
            raise DeployError("Render API returned a different deploy than requested")

        status = deploy.get("status")
        commit = deploy.get("commit")
        commit_id = commit.get("id") if isinstance(commit, dict) else None
        if commit_id is not None and commit_id != sha:
            raise DeployError(
                f"deploy {deploy_id} is for commit {_short(commit_id)}, expected {sha[:12]}"
            )

        if status != last_status:
            runtime.log(f"Render deploy {deploy_id}: {status}")
            last_status = status

        if status == LIVE:
            if commit_id != sha:
                raise DeployError(f"deploy {deploy_id} is live but reports no commit SHA")
            return
        if status in FAILED:
            raise DeployError(f"deploy {deploy_id} failed with status {status}")
        if status in STOPPED:
            raise DeployError(
                f"deploy {deploy_id} ended with status {status}: it was cancelled or "
                "superseded before going live"
            )
        if status not in IN_PROGRESS:
            raise DeployError(f"deploy {deploy_id} has unexpected status {_short(status)}")

        remaining = deadline - runtime.clock()
        if remaining <= 0:
            raise DeployError(f"deploy {deploy_id} did not go live in time (last status {status})")
        runtime.sleep(min(POLL_INTERVAL_SECONDS, remaining))


def _deploy_from(response: Response) -> dict:
    body = response.json()
    if isinstance(body, dict) and isinstance(body.get("deploy"), dict):
        body = body["deploy"]
    if not isinstance(body, dict):
        raise DeployError("Render API returned an unreadable deploy")
    return body


def _short(value: object) -> str:
    return repr(value)[:50]


def check_health(runtime: Runtime, backend_url: str, deadline: float) -> None:
    url = f"{backend_url}{HEALTH_PATH}"
    last = "no response"

    while True:
        try:
            response = runtime.http("GET", url, {"Accept": "application/json"})
        except TransportError:
            last = "no response"
        else:
            body = response.json()
            status = body.get("status") if isinstance(body, dict) else None
            if response.status == 200 and status == "ok":
                return
            last = f"HTTP {response.status}, status {_short(status)}"

        remaining = deadline - runtime.clock()
        if remaining <= 0:
            raise DeployError(f"backend health check did not report status ok ({last})")
        runtime.sleep(min(HEALTH_INTERVAL_SECONDS, remaining))


def run_deploy(env: Mapping[str, str], runtime: Runtime) -> None:
    sha = validate_sha(require_env(env, "EXPECTED_SHA"))
    service_id, hook_url = parse_hook_url(require_env(env, "RENDER_DEPLOY_HOOK"), sha)
    api_key = require_env(env, "RENDER_API_KEY")
    backend_url = validate_https_base_url(
        require_env(env, "RENDER_BACKEND_URL"), "RENDER_BACKEND_URL"
    )

    runtime.log(f"Triggering Render deploy of {sha[:12]}")
    deploy_id = trigger_deploy(runtime, hook_url)
    runtime.log(f"Render accepted deploy {deploy_id}")

    wait_for_live(
        runtime, service_id, deploy_id, api_key, sha, runtime.clock() + DEPLOY_TIMEOUT_SECONDS
    )
    runtime.log(f"Deploy {deploy_id} is live with commit {sha[:12]}")

    check_health(runtime, backend_url, runtime.clock() + HEALTH_TIMEOUT_SECONDS)
    runtime.log("Backend health check reports status ok")


# ── verify-staging ───────────────────────────────────────────────────────────


def run_verify_staging(env: Mapping[str, str], runtime: Runtime) -> None:
    sha = validate_sha(require_env(env, "EXPECTED_SHA"))
    if env.get("GITHUB_REF") != f"refs/heads/{MAIN_BRANCH}":
        raise DeployError(f"production deploys must run from {MAIN_BRANCH}")
    repository = require_env(env, "GITHUB_REPOSITORY")
    if not REPOSITORY_PATTERN.match(repository):
        raise DeployError("GITHUB_REPOSITORY is not in owner/name form")
    token = require_env(env, "GITHUB_TOKEN")
    api_url = validate_https_base_url(
        env.get("GITHUB_API_URL") or "https://api.github.com", "GITHUB_API_URL"
    )

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "cd-deploy-verification",
    }
    deadline = runtime.clock() + GITHUB_TIMEOUT_SECONDS
    query = urllib.parse.urlencode(
        {
            "event": "push",
            "branch": MAIN_BRANCH,
            "head_sha": sha,
            "status": "success",
            "per_page": 100,
        }
    )
    runs_url = f"{api_url}/repos/{repository}/actions/workflows/{CD_WORKFLOW_FILE}/runs?{query}"
    runs = _github_json(runtime, runs_url, headers, deadline, "workflow runs").get("workflow_runs")
    if not isinstance(runs, list):
        raise DeployError("GitHub API returned an unreadable list of workflow runs")

    candidates = [run for run in runs if isinstance(run, dict) and _is_staging_candidate(run, sha)]
    for run in candidates:
        jobs_url = f"{api_url}/repos/{repository}/actions/runs/{int(run['id'])}/jobs?per_page=100"
        jobs = _github_json(runtime, jobs_url, headers, deadline, "workflow jobs").get("jobs")
        if not isinstance(jobs, list):
            raise DeployError("GitHub API returned an unreadable list of jobs")
        if any(
            isinstance(job, dict)
            and job.get("name") == STAGING_JOB_NAME
            and job.get("conclusion") == "success"
            for job in jobs
        ):
            runtime.log(f"Commit {sha[:12]} was verified on staging in CD run {int(run['id'])}")
            return

    raise DeployError(
        f"commit {sha[:12]} has no successful staging deploy from a push to {MAIN_BRANCH}. "
        "Deploy it to staging first"
    )


def _is_staging_candidate(run: dict, sha: str) -> bool:
    return (
        run.get("path") == CD_WORKFLOW_PATH
        and run.get("event") == "push"
        and run.get("head_branch") == MAIN_BRANCH
        and run.get("head_sha") == sha
        and run.get("conclusion") == "success"
        and isinstance(run.get("id"), int)
    )


def _github_json(
    runtime: Runtime, url: str, headers: Mapping[str, str], deadline: float, what: str
) -> dict:
    response = get_with_retry(runtime, url, headers, deadline, f"GitHub {what}")
    if response.status in (401, 403):
        raise DeployError(
            f"GitHub API refused the request for {what} (HTTP {response.status}). "
            "The job needs permissions: actions: read"
        )
    if response.status != 200:
        raise DeployError(f"GitHub API returned HTTP {response.status} for {what}")
    body = response.json()
    if not isinstance(body, dict):
        raise DeployError(f"GitHub API returned an unreadable response for {what}")
    return body


# ── Entry point ─────────────────────────────────────────────────────────────

COMMANDS = {"deploy": run_deploy, "verify-staging": run_verify_staging}


def main(
    argv: list[str] | None = None,
    env: Mapping[str, str] | None = None,
    runtime: Runtime | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=sorted(COMMANDS))
    args = parser.parse_args(argv)
    runtime = runtime or Runtime()
    env = os.environ if env is None else env

    try:
        COMMANDS[args.command](env, runtime)
    except DeployError as error:
        runtime.log(f"::error::{error}")
        return 1
    except Exception as error:
        # Report only the exception type: its message may contain a URL or token
        runtime.log(f"::error::unexpected internal error ({type(error).__name__})")
        return 1

    runtime.log(f"{args.command}: verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
