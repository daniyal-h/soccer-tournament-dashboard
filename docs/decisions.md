# Architecture Decision Records

This document records every significant technical decision made in this project, the alternatives considered, and the reasoning behind each choice. The goal is to make the thinking behind the codebase visible to anyone reading it, including future contributors and anyone reviewing this project.

Each record describes the decision as it was made at the time. When later work amends or supersedes part of a decision, the original text is kept and a dated **Status** line and **Update** note are added to that record. Records without a Status line remain in effect as written.

---

## 1. Backend Language: Python with FastAPI

**Decision:** Use Python and FastAPI for the backend API.

**Alternatives considered:**
- Node.js with Express (TypeScript)
- Node.js with Express (JavaScript)

**Reasoning:**

The frontend is already written in TypeScript, so using Node.js for the backend would mean a single language across the full stack. While this reduces context switching, it also means the project demonstrates only one language. Python was used during a prior co-op placement for statistical data analysis, so the language itself is not new. What is new is using Python in a backend web service context with FastAPI.

FastAPI was chosen over Flask because it is modern, async-first, and generates automatic interactive API documentation at `/docs` out of the box via OpenAPI. It also has a strong dependency injection system via `Depends()` which maps directly to the Dependency Inversion principle from SOLID.

Using Python on the backend alongside TypeScript on the frontend demonstrates stack breadth, which is a deliberate resume differentiator for software engineering roles.

---

## 2. Database: PostgreSQL

**Status:** Accepted, amended 2026-12-20 (Global Search dropped)

**Decision:** Use PostgreSQL as the primary database.

**Alternatives considered:**
- MongoDB (NoSQL)
- SQLite

**Reasoning:**

MongoDB and NoSQL experience already exists from a prior co-op where it was used for a React Native health application. Using it again here would add nothing new to the resume. PostgreSQL fills a gap by demonstrating relational database experience including schema design, migrations, indexing, and SQL queries.

PostgreSQL also provides full-text search via `tsvector` and `tsquery` which powers the Global Search feature without needing a separate search service. This keeps the stack simple while still delivering a real search implementation.

SQLite was ruled out because it is not suitable for a deployed production environment with concurrent requests.

**Update (2026-12-20):** The Global Search feature was dropped, and its backend files were removed on 2026-06-29 (`fbf6735`, `9b8fb93`, merged in #170). `tsvector` full-text search is therefore not used. The choice of PostgreSQL as the primary database is unchanged.

---

## 3. Frontend Hosting: Vercel

**Decision:** Deploy the React frontend on Vercel.

**Alternatives considered:**
- Netlify
- Render static sites
- GitHub Pages

**Reasoning:**

Vercel is purpose-built for React and Next.js deployments. It provides automatic preview deployments on every pull request, which serves as a staging environment for the frontend without any additional configuration. Deploys trigger automatically on merge to main with no extra CI step required. The free tier is generous and well suited for a portfolio project with low traffic.

Vercel preview deployments also mean every PR has a live URL that can be reviewed before merging, which is a professional workflow worth demonstrating.

---

## 4. Backend Hosting: Render with Docker

**Status:** Accepted, amended 2026-12-20 (database hosted on Neon)

**Decision:** Deploy the FastAPI backend on Render using a Docker container.

**Alternatives considered:**
- Railway
- Fly.io
- Heroku

**Reasoning:**

Render supports Docker deployments on its free tier, which means the same `docker-compose` setup used locally translates directly to production. This keeps the local and production environments consistent and avoids the "works on my machine" problem.

Render also provides a managed PostgreSQL database on the free tier, which means the backend and database are co-located on the same platform and the connection between them is straightforward to configure.

Railway and Fly.io are both strong alternatives but Render was chosen for its simplicity and the convenience of having the database and backend on the same platform.

**Update (2026-12-20):** The backend is still deployed on Render with Docker, but the PostgreSQL database is hosted on Neon rather than Render's managed PostgreSQL. Neon is first referenced in the repository on 2026-06-07 (#105 to #107), including the guard in `backend/alembic/env.py` that refuses to run migrations against a `neon.tech` URL when `ENVIRONMENT=development`. The database moved to Neon because its free tier did not expire, whereas a free Render PostgreSQL database expires after a limited period.

---

## 5. External Data Source: API-Football

**Decision:** Use API-Football as the external soccer data provider.

**Alternatives considered:**
- football-data.org
- SportMonks
- Scraping public sources

**Reasoning:**

API-Football provides comprehensive coverage of the FIFA World Cup including standings, fixtures, player statistics, and team data. The free tier offers 100 requests per day which is sufficient when combined with the PostgreSQL caching layer. The paid tier is available if needed and switching to it requires only a single environment variable change with no code modifications.

football-data.org was considered but has less comprehensive player statistics coverage. Scraping was ruled out entirely due to reliability and legal concerns.

---

## 6. Caching Strategy: PostgreSQL Response Cache

**Status:** Accepted, amended 2026-12-20 (cache contents and stale fallback)

**Decision:** Cache all API-Football responses in PostgreSQL with a TTL per data type.

**Alternatives considered:**
- Redis
- In-memory caching
- No caching, direct API calls

**Reasoning:**

The API-Football free tier allows 100 requests per day. Without caching, a single user loading the app could exhaust this quota in minutes. Caching responses in PostgreSQL means the API is called once per data type per TTL window, and all subsequent requests are served from the database.

Redis would be a more conventional caching solution but adds another service to the stack and the free tier on Render does not include Redis. Since PostgreSQL is already in the stack, using it for caching keeps the architecture simple. The cache table stores a `cache_key`, `payload`, `last_updated`, and `expires_at` column, which is sufficient for a cache-aside strategy.

A stale fallback is also implemented: if API-Football is unavailable when the cache expires, the last known good response is served with a "data may be delayed" notice rather than returning an error to the user.

**Update (2026-12-20):** The PostgreSQL cache and the reasoning for choosing it over Redis still hold, but what is cached changed once data refresh moved into scheduled jobs (ADR 13):

- User-facing requests never call API-Football. API-Football is called only by the admin refresh jobs, which write to the database and invalidate affected cache entries.
- `cache_entries` stores the backend's own response payloads, built from the database, with TTLs chosen per data type and tournament phase.
- There is no stale fallback of cached API-Football responses: an expired entry is rebuilt from the database.
- The "data may be delayed" notice exists for match events only. It is based on how recently the match events refresh job succeeded (#105, 2026-06-07).

---

## 7. Player Stats: Daily Seed Job via GitHub Actions

**Status:** Superseded by [ADR 13](#13-data-refresh-authenticated-admin-endpoints-triggered-by-an-external-scheduler) (2026-06-02)

**Decision:** Pre-seed all player statistics into PostgreSQL once per day via a scheduled GitHub Actions workflow rather than fetching on demand.

**Alternatives considered:**
- Fetch player stats live on page load
- Fetch and cache per team on demand

**Reasoning:**

Fetching player stats for all 48 World Cup teams requires 48 separate API requests (one per team). Doing this on demand when a user visits the leaderboard would exhaust the entire free tier daily quota in a single page load. Pre-seeding on a daily schedule means the quota is used once per day in a controlled, predictable way.

The trade-off is that player stats are updated daily rather than in real time. This is acceptable because player statistics (goals, assists, cards) only change when a match is played, which happens a few times per day at most during the tournament. A "stats updated daily" label on the leaderboard sets the correct expectation for users.

**Update (2026-12-20):** A scheduled GitHub Actions workflow (`.github/workflows/refresh.yml`) was used for data refresh from 2026-05-22. It ran database-side refresh scripts for standings, and later matches, every 5 minutes; the repository history shows no daily player statistics job in it. The schedule was halted in #97 (2026-06-01) because scheduled runs proved unreliable (see ADR 13), and the workflow and scripts were removed in #98 (2026-06-02), when refresh logic moved into the backend behind authenticated HTTP endpoints (ADR 13). Player data is now refreshed daily through `refresh-team-squads` and `refresh-player-leaderboards`. The "stats updated daily" label was not implemented. The quota reasoning above still motivates the daily cadence.

---

## 8. Preference Storage: localStorage over Cookies

**Decision:** Store the tournament selector preference in localStorage rather than a cookie.

**Alternatives considered:**
- Browser cookies
- Backend user session (requires authentication)

**Reasoning:**

Cookies are sent with every HTTP request to the backend automatically by the browser. For a UI-only preference like the selected tournament, this is unnecessary overhead. The backend has no use for this value and does not need to receive it on every request.

localStorage is the standard browser mechanism for storing client-side preferences. It persists across sessions, is easy to read and write in JavaScript, and keeps the preference entirely on the client where it belongs.

A backend user session was ruled out because the app has no authentication system. Adding auth solely to persist a tournament preference would be significant over-engineering.

---

## 9. Sorting: Server-side via Database Query

**Status:** Accepted, amended 2026-12-20 (leaderboard shape)

**Decision:** Sort player leaderboard results server-side via a PostgreSQL `ORDER BY` query rather than client-side in React.

**Alternatives considered:**
- Client-side sorting in React after fetching results

**Reasoning:**

Client-side sorting only operates on the data that has already been fetched. If the backend returns the top 10 players sorted by goals and the user then sorts by assists, the result is the top 10 assist providers within that goals-sorted subset, not the actual top 10 assist providers in the tournament. This produces incorrect rankings.

Server-side sorting ensures the database applies the sort across all players before returning the top 10, which guarantees correct results regardless of which column the user sorts by. Each sort triggers a new request to the backend with the sort parameter, and the backend queries the database accordingly.

**Update (2026-12-20):** The principle is unchanged, but the implemented leaderboard differs in shape. Each category (`goals`, `assists`, `yellow_cards`) is a separate request with a `category` parameter, and the backend returns the top 20 rows for that category, ordered by the stored `rank` (`ORDER BY rank LIMIT 20`). Ranks come from API-Football's top-player endpoints during the leaderboard refresh, rather than from sorting all players' statistics in the database.

---

## 10. Branching Strategy: Trunk-based Development

**Decision:** Use trunk-based development where `main` is always production and all work happens on short-lived feature branches merged directly to `main` via pull request.

**Alternatives considered:**
- Gitflow with a permanent `development` branch between features and `main`

**Reasoning:**

Gitflow was used in a prior group project where a `development` branch accumulated work from multiple contributors before being merged to `main` at the end of each sprint. For a solo project deploying continuously, this adds overhead with no benefit. There are no other contributors to coordinate with and no sprint-based release schedule.

Trunk-based development with squash-and-merge to `main` keeps the main branch history clean and readable. Each squash commit represents one meaningful unit of work. The CI pipeline and branch protection rules on `main` provide the safety gate that the `development` branch provided in Gitflow.

---

## 11. API Versioning: Routes under /api/v1

**Decision:** Structure all backend routes under the `/api/v1/` prefix from day one.

**Alternatives considered:**
- No versioning, flat route structure

**Reasoning:**

Adding versioning from the start costs nothing and makes future changes safer. If the response contract for an endpoint needs to change in a breaking way, a `/api/v2/` version can be introduced without removing the existing `/api/v1/` endpoints. This means the frontend can be updated independently without a coordinated cutover.

Flat routes with no versioning make breaking changes significantly harder to manage once the frontend is deployed and consuming the API.

---

## 12. Tournament-agnostic Architecture

**Decision:** Design the entire backend to be tournament-agnostic by passing a `tournament_id` parameter through every route rather than hardcoding World Cup 2026.

**Alternatives considered:**
- Hardcode World Cup 2026 throughout the codebase

**Reasoning:**

The World Cup begins in June 2026, which means there is no live World Cup data available during development. By making the architecture tournament-agnostic, any tournament supported by API-Football (Champions League, domestic leagues, Copa America) can be used as a data source during development and testing. A dropdown in the navbar allows the user to select the tournament, with World Cup 2026 as the default.

Hardcoding the tournament would have made it impossible to test against real live data before the tournament begins and would have produced a less reusable and less interesting architecture.

---

## 13. Data Refresh: Authenticated Admin Endpoints Triggered by an External Scheduler

**Status:** Accepted (2026-06-02, #98). Supersedes ADR 7. Recorded 2026-12-20.

**Decision:** All tournament data refresh logic lives in the backend and runs when an external scheduler calls authenticated admin endpoints (`POST /api/v1/admin/tournaments/refresh-*` with `Authorization: Bearer <ADMIN_TOKEN>`). The application contains no scheduler of its own.

**Alternatives considered:**
- Scheduled GitHub Actions workflows running database-side refresh scripts (the approach used from 2026-05-22 until #97 and #98; see ADR 7)

**Reasoning:**

Scheduled GitHub Actions runs proved unreliable for this workload: during a test with a 5-minute schedule, the workflow ran only three times in ten hours. The schedule was halted in #97, and #98 decoupled refresh from any particular scheduler by moving the logic into the backend behind HTTP endpoints, "so any cron job can trigger update". Keeping the logic behind HTTP endpoints means:

- API-Football access, transformation, database writes and cache invalidation are all owned by the backend, reusing its services and repositories.
- The scheduler only triggers endpoints. It holds the admin token but no API-Football credentials or refresh logic, so it can be replaced without code changes.
- Refresh endpoints are rate limited (3/min) and each run is recorded in the `refresh_jobs` table. One tournament failing does not stop the others.
- Tournaments outside their refresh window, such as concluded tournaments, are skipped and served from stored data.

The current scheduling provider is cron-job.org; schedules are listed in the root README under "Scheduled Data Refresh".

---

## 14. Backend Deploy Verification: Render API with Staging-verified Promotion

**Status:** Accepted (2026-12-21, #184).

**Decision:** GitHub Actions is the only trigger for backend deploys. The CD workflow calls the Render deploy hook with the exact commit SHA, then follows that deploy through the Render API with a scoped, read-only API key. It reports success only when the deploy is live for the expected commit and `/api/v1/health` reports `"status": "ok"`. Production can be promoted only from `main`, and only for a commit with a successful staging deploy job.

**Alternatives considered:**
- Polling `/api/v1/health` after calling the hook (the previous approach)
- Returning the deployed commit SHA from `/api/v1/health` and polling until it matches
- Building one image in CI and deploying the same image to both environments

**Reasoning:**

The previous health polling reported success as soon as the old instance answered, so CD could go green before the new deploy was built, or even after it failed. `/api/v1/health` also returns HTTP 200 when its status is `error`.

Returning the commit SHA from the health endpoint would add a setting and change the API contract. It would also turn a failed deploy into a timeout instead of an explicit failure. The Render API reports the deploy's own status and commit. A scoped key limited to "Deployment information: Read" can read that status but cannot trigger or change deploys. The hook triggers the deploy, is called once and is never retried, because Render documents no way to make a repeated hook request safe.

The script fails closed: a hook response without a deploy ID, an unrecognised status, a SHA mismatch, an unhealthy backend or a timeout all fail the job. It does not search the deploy history for a matching deploy, because history cannot reliably tell this run's deploy apart from another deploy of the same commit.

Building one image and promoting it would guarantee the same artifact in both environments. It would also need a container registry and image-backed Render services, which is more infrastructure than this project needs. Promotion is therefore "same commit, verified on staging" rather than "same artifact".

---

## 15. Rate-limit Client Identity: Cloudflare's CF-Connecting-IP

**Status:** Accepted (2026-12-22, #186).

**Decision:** Rate limits are keyed on the `CF-Connecting-IP` header, which Cloudflare sets in front of Render. IPv6 clients are counted per /64 prefix, and IPv4-mapped IPv6 addresses are treated as IPv4. When the header is missing or is not a valid IP address, the limiter falls back to the connecting address. `X-Forwarded-For` and the other client-supplied headers are never trusted. Admin routes check their limit before the admin token, so failed authentication attempts count towards it.

**Alternatives considered:**
- The first `X-Forwarded-For` value (the previous approach)
- The `X-Forwarded-For` entry a fixed number of hops from the right
- The connecting address alone

**Reasoning:**

Staging requests with forged headers on 2026-12-22 showed how Render forwards a request. Cloudflare and Render's internal proxy append to `X-Forwarded-For` without removing what the client sent, so its first value is client-controlled. That made the previous key forgeable: a client got a fresh bucket for every made-up address. `CF-Connecting-IP` always held the real client address. Cloudflare rejected a request that sent its own `CF-Connecting-IP` (error 1000), and replaced a forged `True-Client-IP`. `Forwarded` passed through unchanged. Requests from two networks gave two different addresses.

Counting a fixed number of hops from the right of `X-Forwarded-For` also gave the real address, but it depends on Render keeping exactly two proxies in front of the app. One hop fewer would make the key forgeable again, and one more would key on a shared Cloudflare address. The connecting address is Render's internal proxy, which differs between requests and is shared by all clients, so it cannot separate them.

The fallback is chosen to fail closed. Behind a proxy it puts clients into a shared bucket, which makes limits stricter rather than bypassable. Locally and in Docker Compose, where there is no Cloudflare, it is the client's own address, as before.

One IPv6 connection usually controls a whole /64, so counting each IPv6 address separately would let one client rotate through new buckets.

**Limitations:**
- This relies on Render continuing to serve the backend through Cloudflare. Whether the backend can be reached without passing through Cloudflare was not verified. If Render's routing changes, re-run the forged-header check on staging.
- Counting failed authentication attempts means anyone sending from the scheduler's address can use up the admin limit and delay a refresh. cron-job.org sends from shared addresses. This was accepted because guessing the token is now capped at 3 attempts per minute per route for each client, where before it was unlimited.
- The admin limit runs through slowapi's internal `_check_request_limit` (pinned at 0.1.9). The admin rate-limit tests fail if an upgrade changes it.

## 16. Refresh Window and Failure Isolation

**Status:** Accepted (2026-12-22, #187).

**Decision:**
- Tournament-based refreshes include a tournament until 1 day after its `end_date` (`REFRESH_POST_END_GRACE_DAYS` in `backend/app/constants/external_apis.py`), and the window is computed from the UTC date. `margin_days` applies only before `start_date`.
- When one tournament (or match) fails, the refresh rolls back the session before recording the failure and moving on. A failure outside the loop rolls back before the job is marked failed.
- Starting a job marks jobs of the same name that have been `running` for more than 30 minutes as `failed` (`STALE_RUNNING_JOB_AFTER` in `backend/app/constants/refresh_jobs.py`).
- Overlapping runs of the same job are not locked.

**Alternatives considered:**
- Stopping at `end_date` (the previous behaviour)
- Extending the window only for team rankings and player leaderboards
- A longer grace period, or a `margin_days` that also applies after the end
- A separate database session per tournament, instead of a rollback
- A per-job PostgreSQL advisory lock against overlapping runs

**Reasoning (refresh window):**

The daily rankings and leaderboards jobs ran at 05:45 and 05:30 UTC. A final played on `end_date`, like the 2026 World Cup final at 19:00 UTC on 2026-07-19, finished after that day's runs, and the next day's runs no longer selected the tournament. The refresh therefore could not assign final ranks or fetch the final's statistics (FR-1 in the remediation backlog). One extra day covers a final that ends late on `end_date` for any daily run time. Applying it to every job keeps one shared rule, and it costs at most one more day of API-Football requests per tournament. Tournaments that ended earlier are still skipped, so quota use stays bounded.

Using the UTC date makes the window independent of the server's time zone, consistent with the UTC kickoff times stored for matches.

**Reasoning (failure isolation):**

All refreshes in one request share a session. An integration test that broke the standings unique index for one tournament showed that, without a rollback, every later database call in the run failed with `PendingRollbackError`. That included marking the job failed, so the refresh raised (the endpoint returns 500) and the job stayed `running`. A rollback per item is the smallest change that restores the session. It also discards partial work that a later commit would otherwise have saved, for example rankings updated for some teams before an error. A separate session per tournament would also isolate failures, but it would change how every update service receives its session.

A crashed process cannot finalize its job, and the match events delay notice treats a `running` latest job as still in progress. Expiring old `running` jobs when the next run starts needs no schema change and no background task. 30 minutes is meant to stay above any normal run, including the paginated squad refresh, so that a run still working is not marked failed. Run durations have not been measured: if a job regularly takes longer, raise the threshold.

Every refresh write replaces or upserts one tournament's (or one match's) rows, in a single transaction except for squads, which commit players before squad registrations. The next scheduled run rewrites them. Two overlapping runs therefore either both succeed, or one hits a database error that the rollback isolates and the next run repairs. A lock would add a new failure mode (a lock held by a stuck run) to prevent nothing more than that. If an overlap is later shown to leave data wrong after the next run, add a per-job advisory lock.

**Limitations:**
- A final postponed by more than a day past `end_date` is not picked up. The tournament's `end_date` would need correcting.
- A crashed run's job stays `running` until the next run of the same job starts, so after a tournament's last scheduled run it can remain `running`. This only affects the delay notice for live matches, and none are live by then.
- Overlapping runs can both call API-Football for the same tournament, which uses extra quota.

## 17. Migrations Applied at Startup and Tested on the Production PostgreSQL Version

**Status:** Accepted (2026-12-22, #188).

**Decision:**
- Every environment applies the Alembic migrations when the backend starts. The backend Dockerfile (used by Render) already ran `alembic upgrade head` before the server; Docker Compose now does the same instead of overriding it, and the CI smoke test no longer runs a separate migration step.
- The integration tests build their schema with `alembic upgrade head` instead of `Base.metadata.create_all`, and check that the migrated schema matches the models (`alembic.autogenerate.compare_metadata`), that the history has one head, and that every `updated_at` column has its trigger.
- Neon (PostgreSQL 18.7, checked by the maintainer on 2026-12-22), Docker Compose and the integration tests all use PostgreSQL 18.

**Alternatives considered:**
- Keeping the manual `docker compose exec backend alembic upgrade head` step
- A separate CI job that runs the migrations, instead of running them in the existing integration tests
- A full `downgrade base` and `upgrade head` round trip in the tests
- Keeping PostgreSQL 16 for the tests

**Reasoning:**

`create_all` builds the schema from the models, so a broken migration, a migration that disagrees with the models, or a missing trigger could not fail any test. Before this change the `player_leaderboards` table had no `updated_at` trigger, which went unnoticed. Running the existing integration tests on the migrated schema tests the migrations on every push inside the required "Backend tests" job, with no new required check to coordinate with branch protection.

Applying migrations at startup in Compose makes a fresh local stack usable with one command and matches what Render already does. A failed migration stops the backend from starting, which the CI smoke test then reports.

A downgrade round trip was not added because downgrades never run in a deployed environment, and an existing applied migration with a broken downgrade could not be fixed in place. New migrations with a `downgrade()` are still checked manually on a disposable database, as `CLAUDE.md` requires.

**Limitations:**
- The drift check does not compare everything: by default Alembic does not compare server defaults, enum values or triggers. Trigger coverage has its own test; enum values are covered only by the tests that use them.
- Only the major version is aligned. Neon applies minor updates itself, and the `postgres:18` image tag follows the latest 18.x release.
- In Compose, `--reload` restarts only the server, not the migration, so new migrations are applied when the backend container restarts.

## 18. One Error Envelope for Every Error Response

**Status:** Accepted (2026-12-27, #189).

**Decision:** Every error response uses the `{"error": {"status", "code", "message"}}` envelope, built in one place (`error_response` in `backend/app/schemas/errors.py`). Besides `AppError` and the rate-limit handler, handlers registered in `app/main.py` now cover request validation (`422`, `VALIDATION_ERROR`), unknown routes and wrong methods (`404` `NOT_FOUND`, `405` `METHOD_NOT_ALLOWED`), and unhandled exceptions (`500`, `INTERNAL_ERROR`). `get_db` raises a new `ServiceUnavailableError` (`503`, `SERVICE_UNAVAILABLE`) instead of `HTTPException`. Status codes are unchanged, including `422` for a missing admin `Authorization` header.

**Alternatives considered:**
- Keeping FastAPI's `{"detail": ...}` bodies and documenting them as exceptions (the previous state)
- Returning `403 UNAUTHORIZED` for a missing `Authorization` header, like a wrong token
- Including FastAPI's validation error list in the envelope

**Reasoning:**

The frontend reads only the envelope, so any other body became `UNKNOWN_ERROR` with no code to act on, and each exception had to be documented and remembered. Keeping the status codes means that anything checking only the status, such as scheduler alerting or the CI smoke test, behaves as before. Answering a missing header with `403` would have been more consistent with a wrong token, but it would change a status code that a monitor might rely on, for no gain to the frontend, which never calls admin routes.

The validation message names the invalid parameters (`Invalid request: query.group`) but not the submitted values, so the envelope never repeats request input. FastAPI's full error list was left out for the same reason, and because no client uses it. Starlette re-raises an unhandled exception after the `500` handler responds, so Sentry still reports it; a unit test checks this.

**Limitations:**
- Bodies no longer contain `detail`. Anything that parsed `detail` from a `422` or `503` must read `error.message` instead. No such consumer is known.
- The generated OpenAPI schema (`/docs`) still describes `422` responses with FastAPI's default `HTTPValidationError`.
- A `500` produced by Starlette's outermost error middleware does not pass through the CORS middleware, so a browser still cannot read its body. This is unchanged.

## 19. API Contract Check: Committed OpenAPI Snapshot and Guard Tests

**Status:** Accepted (2026-12-27, #189).

**Decision:** The backend's OpenAPI schema is committed as `docs/api/openapi.json` (generated by `python -m app.openapi_snapshot`, without the non-production `/rate-limit` route). A backend unit test fails when it is out of date. A frontend Vitest test (`src/api/contract.test.ts`) builds sample responses from it for every GET route under `/tournaments` and `/matches`, and requires each frontend API function, with its type guard, to accept them. The samples contain every declared field, and across them every enum value and both sides of every nullable field are used. The test also requires a frontend API function for every such route, and checks that the requested path matches the backend's.

**Alternatives considered:**
- Generating TypeScript types from the schema with `openapi-typescript` and checking the hand-written types against them at compile time
- Replacing the hand-written guards and types with Zod schemas, written by hand or generated from the OpenAPI schema (for example with `orval` or `openapi-zod-client`)
- Hand-written JSON fixtures shared by backend and frontend tests
- Doing nothing, which the backlog allowed (D-14)

**Reasoning:**

The runtime guards decide whether the frontend accepts a response, so they are what a schema change can break. Testing them against the schema catches a renamed or removed field, a field that becomes nullable, and a new enum value the frontend does not know. Generated types would only check the TypeScript types, which the guards do not depend on, and would add a dependency and a generation step. Zod would merge each guard and its type into one schema and give clearer validation errors. But hand-written Zod schemas can drift from the backend just as the guards can, so they would still need this snapshot check. Generated schemas would avoid the drift, but they would replace every guard and its tests, and add a runtime dependency to the bundle and a generation step. Hand-written fixtures would drift like the types they are meant to check.

The snapshot puts every contract change in the diff for review. Both checks run in the existing "Backend tests" and "Frontend tests" jobs, so no CI job or required check changed. The snapshot is loaded by a Vitest global setup file (`frontend/vitest.global-setup.ts`), which searches upwards for it, so the test also runs from Stryker's sandbox.

**Limitations:**
- Field types are checked only as far as each guard checks them. A guard that does not inspect a field cannot fail when that field changes.
- A field added by the backend passes, as it is backward compatible.
- Error bodies are not in the OpenAPI schema. The error envelope is checked by separate tests on each side.
- The snapshot depends on the FastAPI and Pydantic versions. Upgrading them can change it without any API change; regenerate it and review the diff.
