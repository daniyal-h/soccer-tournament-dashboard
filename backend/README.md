# Backend

FastAPI backend for MatchTrack.

The backend exposes the versioned REST API used by the frontend, manages API-Football access, handles PostgreSQL caching, and keeps external API keys away from the browser, because leaking secrets to users would be a bold career choice.

---

## Tech Stack

- Python
- FastAPI
- Uvicorn
- SQLAlchemy
- Alembic
- PostgreSQL
- Requests (API-Football client)
- Pydantic Settings
- slowapi (rate limiting)
- structlog (request logging)
- Sentry
- pytest
- testcontainers (integration tests)
- mutmut
- Ruff

---

## Setup

Create and activate the virtual environment:

```bash
python -m venv venv
source venv/Scripts/activate   # Git Bash on Windows
# .\venv\Scripts\Activate.ps1  # PowerShell
# source venv/bin/activate     # macOS / Linux / WSL
```

Install dependencies (runtime and development tools such as pytest, Ruff and mutmut):

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
```

Start the development server:

```bash
python -m uvicorn app.main:app --reload
```

The API runs at:

```txt
http://localhost:8000
```

Interactive API docs:

```txt
http://localhost:8000/docs
```

Health check:

```txt
http://localhost:8000/api/v1/health
```

Response:

| Field       | Values                                                    |
| ----------- | --------------------------------------------------------- |
| `status`    | `ok` when both checks pass, otherwise `error`             |
| `version`   | value of the `VERSION` setting                            |
| `checks`    | `database` and `cache` (the `cache_entries` table) status |
| `timestamp` | UTC ISO timestamp                                         |

If the database connection cannot be opened, the endpoint returns `503` instead.

---

## Environment Variables

Two environment files are used depending on how the backend is run:

### Local development (`.env`)

Used when running the backend directly (e.g. `uvicorn`).

```env
DATABASE_URL=postgresql://app_user:app_password@localhost:5432/app_db
SENTRY_DSN=
ENVIRONMENT=development
VERSION=0.1.0
ADMIN_TOKEN=your_admin_token_here
API_FOOTBALL_API_KEY=your_api_football_api_key
```

### Docker environment (`.env.docker`)

Used when running via Docker Compose.

```env
DATABASE_URL=postgresql://app_user:app_password@db:5432/app_db
SENTRY_DSN=
ENVIRONMENT=development
VERSION=0.1.0
ADMIN_TOKEN=your_admin_token_here
API_FOOTBALL_API_KEY=your_api_football_api_key
ALLOWED_ORIGINS=["http://localhost:3000"]
```

Note the hostname difference:

- `localhost` → when running backend locally
- `db` → when running inside Docker (service name)

The backend container uses `.env.docker` via `docker-compose.yaml`.

`DATABASE_URL`, `ADMIN_TOKEN` and `API_FOOTBALL_API_KEY` are required. `ENVIRONMENT`, `SENTRY_DSN`, `ALLOWED_ORIGINS` and `VERSION` are optional; their defaults are defined in `app/core/config.py` (see the settings reference in the [root README](../README.md#backend-settings-reference)). `ALLOWED_ORIGINS` defaults to `["http://localhost:5173"]` (the Vite dev server), so the Docker Compose frontend on port 3000 needs it set as shown above.

Never commit `.env`.

---

## Project Structure

```txt
app/
  api/
    v1/
      clients/          external API clients
      routers/          versioned route handlers
      services/         business logic
      repositories/     database access logic
      api.py            v1 router registration
  constants/            cache TTLs, external API settings, team ranking rules
  core/                 config, database setup, shared app wiring
  middleware/           Request middleware
  models/               SQLAlchemy database models
  schemas/              Pydantic request/response schemas
  utils/                Helper functions
  main.py               FastAPI entry point

tests/
  unit/               isolated service/function tests
  integration/        API + database interaction tests
  fixtures/           reserved for shared test data (currently empty)
```

---

## API Versioning

All backend routes are served under:

```txt
/api/v1
```

User-facing routes:

```txt
GET /api/v1/health
GET /api/v1/tournaments
GET /api/v1/tournaments/{tournament_id}/standings?group={group}
GET /api/v1/tournaments/{tournament_id}/matches
GET /api/v1/tournaments/{tournament_id}/teams
GET /api/v1/tournaments/{tournament_id}/teams/{team_id}/profile
GET /api/v1/tournaments/{tournament_id}/teams/{team_id}/matches
GET /api/v1/tournaments/{tournament_id}/teams/{team_id}/squad
GET /api/v1/tournaments/{tournament_id}/player-leaderboards?category={category}
GET /api/v1/tournaments/{tournament_id}/bracket
GET /api/v1/matches/{match_id}
GET /api/v1/matches/{match_id}/events
```

Admin refresh routes are listed under [Background Refresh Jobs](#background-refresh-jobs). The full reference, including parameters, rate limits and error codes, is in [docs/api/v1.md](../docs/api/v1.md); the generated OpenAPI docs are served at `/docs`.

Versioning keeps the API contract stable when future breaking changes are introduced.

---

## Layering Rules

Routes should stay thin.

```txt
routers → services → repositories → database
```

Guidelines:

- Routers handle HTTP concerns only
- Services contain business logic
- Repositories contain SQL/database queries
- Models define database tables
- Schemas define request/response shapes
- No database queries directly inside route handlers

---

## Database

PostgreSQL is used as the main database and cache layer.

If running the backend locally, ensure `.env` uses `localhost`. If running via Docker, `.env.docker` must use `db` as the host.

Alembic handles migrations. Alembic is already initialized in `alembic/` (configured by `alembic.ini`); do not run `alembic init` again.

Run migrations:

```bash
alembic upgrade head
```

Create a migration:

```bash
alembic revision --autogenerate -m "describe change"
```

When models change:

```bash
alembic revision --autogenerate -m "describe change"
alembic upgrade head
```

---

### Local Database Setup

PostgreSQL runs in Docker for local development.

Start the database container:

```bash
docker compose up -d db
```

Ensure your `.env` contains:

```env
DATABASE_URL=postgresql://app_user:app_password@localhost:5432/app_db
ENVIRONMENT=development
VERSION=0.1.0
SENTRY_DSN=
ALLOWED_ORIGINS=["http://localhost:5173","http://localhost:3000"]
```

Apply migrations to initialize the schema:

```bash
alembic upgrade head
```

Verify the database:

```bash
docker exec -it postgres_db psql -U app_user -d app_db
\dt
```

---

## Caching

The backend caches its own response payloads in PostgreSQL (the `cache_entries` table) to reduce repeated database work. User-facing requests never call API-Football; the external API quota is protected by the scheduled refresh jobs, which are the only callers of API-Football.

Cache entries include:

```txt
cache_key
payload
last_updated
expires_at
```

Rules:

- Unexpired cache is returned immediately (after validation against the response schema)
- An expired entry is treated as a miss: the response is rebuilt from the database and cached again
- TTLs depend on the tournament phase and live match state (`app/constants/cache_ttl.py`, `app/utils/cache_helper.py`); live data uses shorter TTLs than scheduled or completed data
- Refresh jobs invalidate affected cache entries after writing new data
- Match events responses include freshness metadata (`is_delayed`) so the frontend can show a delay notice when the events refresh job has failed or fallen behind during a live match

---

## Background Refresh Jobs

Tournament data refreshes are handled through protected backend admin endpoints.

External schedulers trigger refresh endpoints over HTTP; the current provider is cron-job.org, but any scheduler that can send an authenticated HTTP request works. Schedules are listed in the [root README](../README.md#scheduled-data-refresh). The backend handles API-Football communication, data transformation, database updates, cache invalidation, and recording each run in the `refresh_jobs` table.

Refresh flow:

```txt
Scheduler
    ↓
Admin refresh endpoint
    ↓
Refresh service
    ↓
API-Football client
    ↓
Existing update service
    ↓
Repository/database layer
```

Available refresh endpoints:

```txt
POST /api/v1/admin/tournaments/refresh-standings
POST /api/v1/admin/tournaments/refresh-matches
POST /api/v1/admin/tournaments/refresh-match-events
POST /api/v1/admin/tournaments/refresh-team-rankings
POST /api/v1/admin/tournaments/refresh-team-squads
POST /api/v1/admin/tournaments/refresh-player-leaderboards
```

Refresh services:

```txt
app/api/v1/services/
  refresh_standings.py
  refresh_matches.py
  refresh_match_events.py
  refresh_team_rankings.py
  refresh_team_squads.py
  refresh_player_leaderboards.py

app/api/v1/clients/
  football_api.py
```

The refresh process (general):

1. Finds refreshable tournaments: from `margin_days` before `start_date` until 1 day after `end_date`, in UTC (match events instead target live and recently kicked-off matches). See the [refresh window](../docs/api/v1.md#refresh-triggers)
2. Fetches updated data from API-Football (team rankings are derived from stored knockout results instead)
3. Converts external responses into internal schemas
4. Calls existing update services
5. Upserts database records
6. Invalidates affected caches
7. Stores refresh job results

Refresh responses include summaries:

```json
{
    "message": "Matches refresh completed",
    "resource_name": "Matches",
    "tournaments_checked": 2,
    "tournaments_refreshed": 2,
    "tournaments_skipped": 0,
    "rows_processed": 128,
    "failures": []
}
```

Individual tournament failures do not stop the entire refresh job. Failed tournaments are recorded in the response summary while remaining tournaments continue processing.

Admin refresh endpoints require:

```txt
Authorization: Bearer <ADMIN_TOKEN>
```

The scheduler only triggers endpoints. It does not contain API-Football credentials or refresh logic.

---

## Error Handling

Application errors are raised as `AppError` subclasses (`app/schemas/errors.py`) and converted by a central exception handler registered in `app/main.py` into the standard response shape. Request validation, unknown routes, wrong methods and unhandled exceptions have their own handlers in the same module, so every error response uses this shape:

```json
{
    "error": {
        "status": 404,
        "code": "NOT_FOUND",
        "message": "Tournament not found"
    }
}
```

Rules:

- Known errors return controlled messages (`NOT_FOUND`, `UNAUTHORIZED`, `RATE_LIMITED`, `SERVICE_UNAVAILABLE`)
- Route handlers do not catch exceptions themselves; services raise `AppError` subclasses
- Request validation errors return `422` with code `VALIDATION_ERROR`, naming the invalid parameters without repeating their values
- Unhandled exceptions return `500` with code `INTERNAL_ERROR` and a generic message
- Sentry captures unhandled failures when `SENTRY_DSN` is set
- The codes are listed in [docs/api/v1.md](../docs/api/v1.md#error-format)

### API Contract Snapshot

`docs/api/openapi.json` is a committed snapshot of the OpenAPI schema. `tests/unit/test_openapi_snapshot.py` fails when it is out of date, and the frontend contract test checks the frontend's type guards against it. After changing a route or response model, regenerate it and commit it with the change:

```bash
python -m app.openapi_snapshot
```

See [Contract Snapshot](../docs/api/v1.md#contract-snapshot).

---

## Security

Backend security rules:

- API-Football key stays backend-only
- CORS allows only known frontend origins
- SQL queries must be parameterized
- Sort/filter fields must be whitelisted
- Admin endpoints require token auth
- Secrets must never be logged

---

## Rate Limiting

Rate limiting protects the API and database from abuse.

Limits are applied per client IP with slowapi (`app/middleware/rate_limit.py`) and set per route with `@limiter.limit`. The client IP comes from Cloudflare's `CF-Connecting-IP` header, with IPv6 counted per /64, and falls back to the connecting address when the header is absent, as it is locally ([ADR 15](../docs/decisions.md#15-rate-limit-client-identity-cloudflares-cf-connecting-ip)):

```txt
Tournament- and match-scoped GET endpoints: 60/min/IP
Default (routes without a decorator, e.g. GET /tournaments): 100/min/IP
Admin refresh endpoints: 3/min/IP
Rate-limit test route (non-production only): 5/min/IP
```

Rate limit counters are kept in memory per process. Exceeded limits return `429` with code `RATE_LIMITED`.

Admin routes check the limit before the admin token (`enforce_route_limit`), so failed authentication attempts count towards it as well. The token itself is compared in constant time (`app/core/auth.py`).

---

## Observability

The backend provides:

- Sentry exception reporting (when `SENTRY_DSN` is set)
- Request logging middleware (`app/middleware/logging.py`, using structlog)
- Refresh job records in the `refresh_jobs` table (status, start and finish times)
- Refresh summaries and failure tracking in admin endpoint responses
- Health endpoint for uptime monitoring

Cache hits and misses are not currently logged.

Request logs include the following fields (requests to `/api/v1/health` are not logged), and each response carries the request ID in an `X-Request-ID` header:

```txt
method
path
status_code
duration_ms
request_id
```

---

## Testing

Tests cover:

- Service business rules
- Repository/database queries
- API response transformations
- Cache hit and miss behavior
- Refresh job processing
- Error handling
- Security middleware

Run all tests:

```bash
pytest
```

Run unit tests:

```bash
pytest tests/unit
```

Run integration tests (Docker must be running):

```bash
pytest tests/integration
```

The integration tests start a `postgres:18` container, the same major version as Docker Compose and Neon, and build its schema with `alembic upgrade head`, so a broken migration fails them. `tests/integration/test_migrations.py` also checks that the migrated schema matches the models, that there is a single migration head, and that every `updated_at` column has its trigger.

Run mutation tests:

```bash
mutmut run
mutmut results
```

### Mutation Testing Report

Reports and analysis are stored in:

```txt
backend/reports/
```

---

## Load Testing

k6 is used for backend load, spike, rate-limit, and stress testing.

Load tests are organized by feature area:

```txt
load-tests/
  constants.js

  standings/
    normalTest.js
    spikeTest.js
    rateLimitTest.js
    stressTest.js

  schedule/
    normalScheduleTest.js
    normalMatchDetailTest.js
    spikeNavigationTest.js
    rateLimitEventsTest.js
    stressNavigationTest.js

  teams/
    normalTeamProfileTest.js
    stressTeamProfileTest.js
    teamNavigationSpikeTest.js

  statistics/
    normalPlayerLeaderboardsTest.js
    playerLeaderboardSpikeTest.js
    stressPlayerLeaderboardsTest.js

  bracket/
    normalBracketTest.js
    bracketSpikeTest.js
    stressBracketTest.js
```

Shared load test values are defined in:

```txt
load-tests/constants.js
```

The constants file contains test identifiers such as the base URL, tournament ID, and match ID. Match-specific tests require a `MATCH_ID` that exists in the current seeded database. Likewise, team-specific tests require a `TEAM_ID`. If the database is reseeded, update the constants **before** rerunning the tests.

### Install k6

Windows:

```bash
winget install GrafanaLabs.k6
```

Verify installation:

```bash
k6 version
```

### Run Standings Load Tests

```bash
k6 run load-tests/standings/normalTest.js
k6 run load-tests/standings/spikeTest.js
k6 run load-tests/standings/rateLimitTest.js
k6 run load-tests/standings/stressTest.js
```

Run the remaining load tests for `Schedule`, `Teams`, `Statistics`, and `Bracket` in the same way.

### Load Testing Reports

Reports and analysis are stored in:

```txt
reports/
```

Current reports:

```txt
reports/standings-load-testing.md
reports/schedule-load-testing.md
reports/teams-load-testing.md
reports/statistics-load-testing.md
reports/bracket-load-testing.md
```

### Notes

- Normal load tests remain below configured endpoint rate limits
- Spike and stress tests intentionally trigger HTTP 429 responses
- HTTP 429 responses are expected behaviour during overload scenarios
- Load tests run from one local IP, so rate-limit tests simulate repeated traffic from the same source
- Heavy stress testing should be performed locally against Dockerized PostgreSQL rather than hosted environments

---

## Formatting

Lint and format with Ruff:

```bash
ruff check .
ruff format .
```

Check without making changes:

```bash
ruff check --no-fix .
ruff format --check .
```

Configuration lives in:

```txt
pyproject.toml
```

---

## Dependency Management

After installing new packages:

```bash
python -m pip freeze > requirements.txt
```

Run this from Git Bash, WSL, macOS or Linux. In Windows PowerShell 5.1, `>` writes UTF-16 files (and `Out-File -Encoding utf8` adds a byte-order mark); use `cmd` redirection instead so the file stays plain UTF-8:

```powershell
cmd /c "python -m pip freeze > requirements.txt"
```

Dev dependencies are managed separately:

```bash
pip install -r requirements-dev.txt
```

`requirements.txt` is used by local setup, Docker builds, CI, and deployment.
`requirements-dev.txt` is used by CI for linting, formatting, and testing tools.

The virtual environment itself is ignored by Git.
