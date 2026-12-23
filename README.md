# MatchTrack

**[Live Demo](https://soccer-tournament-dashboard.vercel.app)** · [Test Plan](docs/test-plan.md) · [Decisions](docs/decisions.md)

A tournament-agnostic soccer dashboard built with World Cup 2026 as the primary use case. Inspired by Fotmob and SofaScore. Features live match schedules, group standings, player stats, and a knockout bracket, all backed by a cached and monitored production deployment.

---

## Current Status

The core tournament dashboard is feature complete, including standings, match schedules, team profiles, player leaderboards, and knockout brackets.

---

## Motivation

Apps like Fotmob and SofaScore are excellent but closed. I wanted to build something that solves the same problem from scratch: a clean, fast soccer dashboard that a fan would actually use during the World Cup. The architecture is tournament-agnostic by design, so any competition supported by API-Football can be loaded via the tournament selector. World Cup 2026 is the default.

This project was built to practice the full software development lifecycle: feature planning, CI/CD, containerized deployment, a comprehensive testing suite, and production monitoring.

---

## Tech Stack

| Layer             | Technology                                                                          |
| ----------------- | ----------------------------------------------------------------------------------- |
| Frontend          | React (TypeScript), deployed on Vercel                                              |
| Backend           | Python/FastAPI, deployed on Render via Docker                                       |
| Database          | PostgreSQL, Neon                                                                    |
| Containerization  | Docker + docker-compose                                                             |
| CI/CD             | GitHub Actions (lint, test, deploy on push to main)                                 |
| Error monitoring  | Sentry (frontend + backend)                                                         |
| Uptime monitoring | Better Stack · [Status Page](https://soccer-tournament-dashboard.betteruptime.com/) |
| External data     | API-Football (historical snapshots + scheduled refresh jobs)                        |

---

## Architecture

```
User (browser)
      |
      | HTTPS
      v
Frontend: React (Vercel)
      |
      | REST API calls
      v
Backend: FastAPI (Render, Docker)
      |              |
      | SQL          | API key via env var
      v              v
PostgreSQL      API-Football
(cache layer)   (external data source)
```

The API key never leaves the backend. The frontend is entirely agnostic to the data source and calls only the FastAPI backend over HTTP. Switching from the free to paid API tier requires a single environment variable change and no code modifications.

---

## Features

### Tournament Selection & Standings

<img src="assets/screenshots/standings.png" width="900" alt="Tournament standings">

A navbar dropdown allows users to switch between tournaments, defaulting to World Cup 2026. The selected tournament is persisted in `localStorage`, while all backend routes accept a `tournament_id` parameter to support a tournament-agnostic architecture. Standings are displayed in collapsible group cards, each containing a table ranked by FIFA tiebreaker rules (points, goal difference, goals scored).

### Match Schedule & Details

<table>
<tr>
<td align="center"><b>Schedule</b></td>
<td align="center"><b>Match Details</b></td>
</tr>
<tr>
<td><img src="assets/screenshots/schedule.png" width="430"></td>
<td><img src="assets/screenshots/match-details.png" width="430"></td>
</tr>
</table>

Matches grouped by date. Live matches auto-refresh only when an active match is in progress. All major events (goals, penalties, cards, substitutions, etc.) within a match can also be viewed by clicking on a match card within the schedule. Data is always served from the backend's PostgreSQL store; if the match events refresh job fails or falls behind during a live match, the latest stored events are still shown along with a delay notice.

### Teams & Profile

<table>
<tr>
<td align="center"><b>Teams</b></td>
<td align="center"><b>Team Profile</b></td>
</tr>
<tr>
<td><img src="assets/screenshots/teams.png" width="430"></td>
<td><img src="assets/screenshots/team-profile.png" width="430"></td>
</tr>
</table>

The Teams page lists every team in the selected tournament, filterable by group and stage, with the final tournament placement shown once the tournament has concluded. Each team has a dedicated profile with an overview (group standing and tournament stats), the team's tournament journey (recent form as W/D/L indicators and matches by stage), and the squad grouped by position.

### Player Stats Leaderboard

<img src="assets/screenshots/statistics.png" width="900" alt="Tournament statistics">

Allows users to view top player leaderboards for the selected tournament. The page focuses on tournament-level player rankings for goals, assists, and yellow cards.

### Knockout Bracket

<img src="assets/screenshots/bracket.png" width="900" alt="Tournament bracket">

The Bracket feature allows users to view the knockout stage progression for the selected tournament. The page focuses on displaying tournament matches by knockout round, including participating teams, scores, match status, and winners.

---

## Running Locally

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running
- An [API-Football](https://www.api-football.com/) API key (free tier)
- To run the tests and tooling on the host: Python 3.13 and Node.js 24 (pinned in [frontend/.nvmrc](frontend/.nvmrc)), the versions CI and the Docker images use

---

### Setup

1. Clone the repository

```bash
git clone https://github.com/daniyal-h/soccer-tournament-dashboard.git
cd soccer-tournament-dashboard
```

---

2. Create environment files

```bash
cp backend/.env.example backend/.env
cp backend/.env.example backend/.env.docker
```

---

3. Configure environment variables

#### Local backend (`.env`)

Used when running the backend directly (e.g. `uvicorn`):

```env
API_FOOTBALL_API_KEY=your_api_key_here
DATABASE_URL=postgresql://app_user:app_password@localhost:5432/app_db
# Optional: leave empty to disable Sentry
SENTRY_DSN=
ENVIRONMENT=development
VERSION=0.1.0
ADMIN_TOKEN=your_admin_token_here
```

#### Docker backend (`.env.docker`)

Used when running via Docker Compose:

```env
API_FOOTBALL_API_KEY=your_api_key_here
DATABASE_URL=postgresql://app_user:app_password@db:5432/app_db
ADMIN_TOKEN=your_admin_token_here
ALLOWED_ORIGINS=["http://localhost:3000"]
```

**Important:**

- `localhost` → when running backend locally
- `db` → when running inside Docker (service name)

#### Backend settings reference

Settings are loaded by `backend/app/core/config.py`.

| Variable               | Required | Default                     | Purpose                                                           |
| ---------------------- | -------- | --------------------------- | ----------------------------------------------------------------- |
| `DATABASE_URL`         | Yes      | none                        | PostgreSQL connection string                                      |
| `ADMIN_TOKEN`          | Yes      | none                        | Bearer token for the admin refresh endpoints                      |
| `API_FOOTBALL_API_KEY` | Yes      | none                        | API-Football key, used only by the refresh jobs                   |
| `ENVIRONMENT`          | No       | `development`               | Environment name; non-`production` values also enable test routes |
| `SENTRY_DSN`           | No       | empty (Sentry disabled)     | Backend Sentry DSN                                                |
| `ALLOWED_ORIGINS`      | No       | `["http://localhost:5173"]` | JSON list of CORS origins allowed to call the API                 |
| `VERSION`              | No       | `0.1.0`                     | Version reported by `/api/v1/health`                              |

The `ALLOWED_ORIGINS` default only covers the Vite dev server (`npm run dev` on port 5173). The Docker Compose frontend is served on port 3000, so set `ALLOWED_ORIGINS=["http://localhost:3000"]` in `.env.docker`, as shown above, for browser requests from the containerized frontend.

---

4. Start the full stack

```bash
docker compose up --build
```

Detached mode (optional):

```bash
docker compose up -d --build
```

---

5. Database migrations

The backend container runs `alembic upgrade head` before starting the server, so the schema is created on an empty database and updated after pulling new migrations. If a migration fails, the backend does not start; see `docker compose logs backend`. After pulling new migrations while the stack is running, restart the backend:

```bash
docker compose restart backend
```

---

6. Open the app

- Frontend: [http://localhost:3000](http://localhost:3000)
- Backend API: [http://localhost:8000](http://localhost:8000)
- API Docs: [http://localhost:8000/docs](http://localhost:8000/docs)
- Health check: [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health) - returns status, version, and DB/cache checks

---

### Seed historical tournament data

After migrations have been applied, load the static tournament snapshots (PowerShell):

```powershell
.\database\scripts\seeds\seed-all.ps1
```

---

### Verify database setup (optional)

```bash
docker exec -it postgres_db psql -U app_user -d app_db
\dt
```

You should see all application tables.

---

### Stopping the stack

```bash
docker compose down
```

To also remove database data:

```bash
docker compose down -v
```

---

## Scheduled Data Refresh

Tournament data is refreshed through authenticated HTTP endpoints (`POST /api/v1/admin/tournaments/refresh-*`, `Authorization: Bearer <ADMIN_TOKEN>`). The application contains no scheduler of its own: any external scheduler can trigger a refresh by calling these endpoints. This keeps cached data up to date while avoiding unnecessary requests to the API-Football free tier.

The current scheduling provider is [cron-job.org](https://cron-job.org). The refresh architecture is not coupled to it; replacing it only requires calling the same endpoints from another scheduler.

| Resource            | Endpoint                                         | Frequency       |
| ------------------- | ------------------------------------------------ | --------------- |
| Match Events        | `/admin/tournaments/refresh-match-events`        | Every minute    |
| Matches             | `/admin/tournaments/refresh-matches`             | Every 5 minutes |
| Standings           | `/admin/tournaments/refresh-standings`           | Every hour      |
| Team Squads         | `/admin/tournaments/refresh-team-squads`         | Daily           |
| Player Leaderboards | `/admin/tournaments/refresh-player-leaderboards` | Daily           |
| Team Rankings       | `/admin/tournaments/refresh-team-rankings`       | Daily           |

Each scheduled refresh:

1. Identifies tournaments within their refresh window (or, for match events, matches that are live or recently kicked off).
2. Fetches the latest data from API-Football. Team rankings make no external call; they are derived from stored knockout results.
3. Transforms external responses into internal models.
4. Upserts database records.
5. Invalidates affected cache entries.
6. Records execution status in the `refresh_jobs` table.

Tournaments outside their refresh window, such as concluded tournaments, are skipped and served from stored data.

```
External Scheduler → Authenticated HTTP Request → Admin Refresh Endpoint → API-Football / Derivations → PostgreSQL → Cache Invalidation
```

---

## Testing

See [docs/test-plan.md](docs/test-plan.md) for the full strategy and live status.

| Type                | Tool                                 | Scope                                                                              |
| ------------------- | ------------------------------------ | ---------------------------------------------------------------------------------- |
| Backend unit        | pytest                               | Individual service functions, cache logic, ranking calculations                    |
| Backend integration | pytest + FastAPI `TestClient`        | Routes and repositories against a disposable PostgreSQL container (testcontainers) |
| Frontend unit       | Vitest + Testing Library             | Hooks, API clients, utilities, components and pages                                |
| Mutation            | mutmut (backend), Stryker (frontend) | Run manually; results in `backend/reports/` and `frontend/reports/`                |
| Load                | k6                                   | Sustained traffic against core endpoints                                           |
| Spike               | k6                                   | Sudden traffic surge simulating World Cup final kickoff                            |
| Stress              | k6                                   | Find the breaking point under increasing load                                      |
| Static analysis     | SonarCloud                           | Runs on every push via GitHub Actions                                              |

The test suites run on the host, not inside the Docker containers: the backend image installs runtime dependencies only.

Run the backend test suite (from `backend/`, with `requirements-dev.txt` installed in a virtual environment):

```bash
cd backend
pytest                    # all tests
pytest tests/unit         # unit tests only
pytest tests/integration  # integration tests; requires a running Docker daemon
```

Run the CD deploy script tests (from the repository root, in the same environment). All HTTP is mocked:

```bash
python -m pytest .github/scripts
```

Run backend mutation tests:

```bash
cd backend
mutmut run
mutmut results
```

Run the frontend test suite:

```bash
cd frontend
npm run test:run          # single run
npm run test:coverage     # with coverage
npm run test:mutation     # Stryker mutation tests
```

---

## Quality Assurance

Quality Highlights

• Mutation scores of 98.42% backend (mutmut, 2,298 of 2,335 mutants killed, June 24, 2026) and 98.5% frontend (Stryker, 2,476 of 2,514 non-ignored mutants killed, June 28, 2026). See [backend/reports/mutation-testing.md](backend/reports/mutation-testing.md) and [frontend/reports/mutation-testing.md](frontend/reports/mutation-testing.md)
• Load, spike and stress testing using k6
• SonarCloud static analysis
• Structured logging and Sentry monitoring

---

## CI/CD Pipeline

Every push to a feature branch runs linting and the full test suite via GitHub Actions. Merging to `main` triggers an automatic deployment to Render staging, awaiting promotion to production. Branch protection on `main` blocks merging until these required CI checks pass: Lint backend, Lint frontend, Type check frontend, Security scan, SonarCloud scan, Backend tests, Frontend tests, and Docker build and smoke test.

```
feature branch → PR → CI (lint + test + SonarCloud) → merge to main → auto-deploy to staging → manual promotion to production
```

The Docker build and smoke test job builds both images, starts the stack (the backend applies the migrations on startup), and passes only when `/api/v1/health` reports `"status": "ok"`. An HTTP 200 alone is not enough.

### Backend Deployment Verification

GitHub Actions is the only deployment trigger for the Render backend services; Render auto-deploy is off. The CD workflow ([.github/workflows/cd.yml](.github/workflows/cd.yml)) runs [.github/scripts/render_deploy.py](.github/scripts/render_deploy.py), which:

1. Calls the environment's Render deploy hook once, with `ref` set to the exact commit (`github.sha`). The hook request is never retried.
2. Fails if the hook does not return a deploy ID. For example, HTTP 202 means another deploy is already in progress.
3. Polls the Render API until that deploy is `live`. It fails on a failed, cancelled, superseded or unrecognised status, and after 25 minutes.
4. Checks that the live deploy is for the expected commit, and that the backend's `/api/v1/health` reports `"status": "ok"`.

Each environment deploys one commit at a time; a newer run waits for the current one to finish.

**Promotion to production** is a manual `workflow_dispatch` run of the CD workflow. It fails unless it runs from `main` and the same commit already has a successful staging deploy job, from a push run of the CD workflow on `main`. To promote, wait for the staging deploy of the latest `main` commit to succeed, then run the workflow. Commits deployed before this verification was added (#184) also count as staging-verified.

**GitHub environment secrets** (set separately in the `Staging` and `Production` environments):

| Secret               | Purpose                                                                                                          |
| -------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `RENDER_DEPLOY_HOOK` | Deploy hook URL of the environment's Render service (`https://api.render.com/deploy/srv-...?key=...`)            |
| `RENDER_BACKEND_URL` | HTTPS base URL of the environment's backend, used for the health check                                           |
| `RENDER_API_KEY`     | Scoped Render API key from the services' workspace, with only the Deploys permission "Deployment information: Read" |

**Manual configuration** (outside the repository):

- Both Render backend services must deploy from Git, because the deploy hook's `ref` parameter only works for Git-backed services. Render turns off auto-deploy for a service when a hook request includes `ref`.
- Restrict the `Production` GitHub environment to the `main` branch, alongside the check in the workflow.
- Vercel builds the frontend with the Node.js version in `engines.node` of [frontend/package.json](frontend/package.json) (24.x), which takes precedence over the project setting.

Cached API responses are stored in PostgreSQL with endpoint-specific TTL policies. Scheduled refresh jobs keep tournament data synchronized while minimizing external API usage.

---

## Project Structure

```
soccer-tournament-dashboard/
  README.md
  docker-compose.yaml
  docs/
    api/
    conventions/
    database/
    user-stories/

  frontend/
    reports/
    src/
      api/
      assets/
      components/
      config/
      constants/
      context/
      hooks/
      lib/
      pages/
      styles/
      types/
      utils/


  backend/
    app/
      api/
        v1/
          clients/
          routers/
          services/
          repositories/
      constants/
      core/
      middleware/
      models/
      schemas/
      utils/

    load-tests/
    reports/
    tests/

  database/
    constants/
    scripts/
      generators/
      seeds/
        generated/
        static/
        seed-all.ps1
    utils/
```

---

## Key Design Decisions

Full reasoning in [docs/decisions.md](docs/decisions.md).

| Decision           | Choice                    | Reason                                                                                             |
| ------------------ | ------------------------- | -------------------------------------------------------------------------------------------------- |
| Backend language   | Python/FastAPI            | Adds stack breadth alongside TypeScript frontend; Python used in prior co-op                       |
| Database           | PostgreSQL                | NoSQL already on resume; relational experience fills the gap                                       |
| Backend caching    | PostgreSQL response cache | Stays within API-Football free tier (100 requests/day) without sacrificing data freshness          |
| Frontend caching   | TanStack Query            | Prevents unnecessary reloads during navigation while preserving controlled refetch logic           |
| Sorting            | Server-side via DB query  | Client-side sorting of a visible subset produces incorrect tournament-wide rankings                |
| Data refresh       | Scheduled admin endpoints | Fetching on demand would exhaust the free tier quota; any external scheduler can trigger refreshes |
| Preference storage | localStorage              | Cookies are sent with every HTTP request, unnecessary overhead for a UI-only preference            |
| Branching          | Trunk-based development   | Continuous solo deployment makes a permanent dev branch overhead with no benefit                   |

---

## Known Limitations and Future Improvements

- Team squads and player leaderboards refresh daily to remain within API-Football free-tier limits.
- Standings refresh hourly and are cached for up to one hour, so they can lag behind live match results during active matches.
- Authentication and user accounts are intentionally out of scope.
- Head-to-head comparisons and historical tournament analytics are natural future extensions.
