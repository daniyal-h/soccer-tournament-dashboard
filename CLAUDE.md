# CLAUDE.md

Instructions for agent-assisted development in this repository. Rules marked **must** or **never** are mandatory project constraints. "Prefer" and "should" are recommendations. For detail, read the linked docs rather than relying on memory.

## Project

MatchTrack is a web dashboard for soccer tournament schedules, standings, brackets, team profiles and player leaderboards. Data comes from API-Football and is stored in PostgreSQL.

- **Backend** (`backend/`): FastAPI, SQLAlchemy 2.0 with synchronous sessions (psycopg2), Alembic, pydantic-settings, slowapi, structlog, Sentry. Python, linted and formatted with Ruff.
- **Frontend** (`frontend/`): React 19, TypeScript, Vite, React Router, TanStack Query, Tailwind CSS v4, shadcn/Radix. Tested with Vitest and Stryker.
- **Database** (`database/`): data generators (Python) and static SQL seeds, applied by `database/scripts/seeds/seed-all.ps1`.
- **Hosting:** frontend on Vercel, backend on Render (Docker), database on Neon PostgreSQL. Data refresh is triggered by an external HTTP scheduler.

## Where Things Live

| Path                                                     | Contents                                                     |
| -------------------------------------------------------- | ------------------------------------------------------------ |
| `backend/app/api/v1/routers/`                            | HTTP routes only                                             |
| `backend/app/api/v1/services/`                           | Business logic, cache handling, refresh jobs                 |
| `backend/app/api/v1/repositories/`                       | All database queries                                         |
| `backend/app/schemas/`                                   | Pydantic response models and `AppError` subclasses           |
| `backend/app/models/`                                    | SQLAlchemy models and enums                                  |
| `backend/app/core/config.py`                             | All backend settings (source of truth for env vars)          |
| `backend/alembic/versions/`                              | Migrations                                                   |
| `backend/tests/unit/`, `tests/integration/`              | Unit tests; integration tests against a PostgreSQL container |
| `backend/load-tests/`                                    | k6 load tests per feature                                    |
| `frontend/src/api/`                                      | API client, per-resource fetchers, runtime type guards       |
| `frontend/src/hooks/`, `pages/`, `components/`, `types/` | Data hooks, routes, UI, shared types                         |
| `database/`                                              | Generators, utilities and seed SQL per tournament            |

Reference docs (read the relevant one before changing that area):

- Setup and overview: [README.md](README.md), [backend/README.md](backend/README.md), [frontend/README.md](frontend/README.md), [database/README.md](database/README.md)
- API contract: [docs/api/v1.md](docs/api/v1.md). Schema: [docs/database/schema.md](docs/database/schema.md)
- Decisions: [docs/decisions.md](docs/decisions.md). Where an ADR is marked Amended or Superseded, its update note (or the superseding ADR) describes the current design, not the original text.
- Testing strategy: [docs/test-plan.md](docs/test-plan.md)

[docs/pre-development-checklist.md](docs/pre-development-checklist.md) and `docs/agentic-development/onboarding-audit.md` are historical records. Do not treat them as current architecture.

## Architecture Rules (mandatory)

- **Backend layering:** routers → services → repositories. Feature routers call services, and database queries live in repositories. The health check router is the only exception: it probes the database directly.
- **Errors:** raise `AppError` subclasses from `backend/app/schemas/errors.py`. The central handler in `backend/app/main.py` builds the error envelope. Do not use try/except in routers for error handling.
- **Rate limiting:** feature, admin and test routes declare `@limiter.limit(...)` with a `request: Request` parameter. Follow the limits used by neighbouring routes. Routes without a decorator fall back to the default in `backend/app/middleware/rate_limit.py`.
- **External API (runtime code in `backend/app/`):** user-facing reads never call API-Football. Only the admin refresh services do, through `backend/app/api/v1/clients/football_api.py`, triggered over HTTP by the external scheduler. The `database/` generators are offline tooling and are outside this rule.
- **Cache:** the PostgreSQL cache (`cache_entries`) stores response payloads built from the database. An expired entry is a miss. Any code that writes persisted application data must invalidate the affected response caches after the write succeeds. That includes caches of dependent resources, for example team profiles built from standings, or team matches and the bracket built from matches.
- **Frontend data:** fetch through the existing per-resource API modules and the shared `useApiQuery` hook, and validate responses with the existing type guards.
- **Schema:** change the database only through new Alembic migrations, with the models updated to match. Never edit a migration that has been applied.
- **Configuration:** settings are read through `config.py` (backend) and `import.meta.env` (frontend). Never rename, add or remove environment variables without approval.

## Commands

Run backend commands from `backend/` with its virtual environment active, and frontend commands from `frontend/`.

| Task                       | Command                                                                                      |
| -------------------------- | -------------------------------------------------------------------------------------------- |
| Backend lint and format    | `ruff check <files>` and `ruff format <files>` (CI: `ruff check .`, `ruff format --check .`) |
| Backend unit tests         | `pytest tests/unit` (one file: `pytest tests/unit/services/test_<name>.py`)                  |
| Backend integration tests  | `pytest tests/integration` (needs Docker running, uses testcontainers)                       |
| Backend full suite (as CI) | `pytest -v --cov=app --cov-report=term-missing`                                              |
| Backend mutation tests     | `mutmut run`, then `mutmut results`                                                          |
| Frontend lint              | `npm run lint`                                                                               |
| Frontend format            | `npx prettier --write <files>` (CI: `npm run format:check`)                                  |
| Frontend type check        | `npx tsc -p tsconfig.app.json --noEmit` and `npx tsc -p tsconfig.node.json --noEmit`         |
| Frontend tests             | `npx vitest run <path>` for targeted runs, `npm run test:run` for all                        |
| Frontend coverage (as CI)  | `npm run test:coverage`                                                                      |
| Frontend build             | `npm run build`                                                                              |
| Frontend mutation tests    | `npm run test:mutation` (report: `frontend/reports/mutation/index.html`)                     |
| Full stack locally         | `docker compose up --build` (the backend applies migrations on startup)                      |
| Seed the local database    | `.\database\scripts\seeds\seed-all.ps1`, from the repository root, in PowerShell             |

Notes:

- Use `npx tsc -p ...` for type checking. Plain `npx tsc --noEmit` checks no files in this project.
- Apply formatting and lint fixes (`ruff format`, `ruff check --fix`, `npx prettier --write`, `npx eslint --fix`) only to the files you changed. Never run them repository-wide, for example `npm run format` or `ruff format .`. Read-only checks such as `ruff check .`, `ruff format --check .`, `npm run lint` and `npm run format:check` may run repository-wide. CI is the authoritative formatting gate.
- A PostToolUse hook ([.claude/hooks/format-edited-file.mjs](.claude/hooks/format-edited-file.mjs)) formats each file changed by the Edit, Write or MultiEdit tools: Ruff for `backend/**/*.py`, Prettier for `frontend/**`. It does not cover files changed through shell commands, file-writing MCP tools or the IDE: format those manually. If it warns that a formatter is unavailable, the file was not formatted. Its `FORMAT_HOOK_*` overrides are for testing the hook only; never set them in normal sessions.
- On Windows PowerShell 5.1, `pip freeze > requirements.txt` writes UTF-16. Use `cmd /c "python -m pip freeze > requirements.txt"`.
- Integration tests build their schema with `alembic upgrade head` on `postgres:18` in testcontainers, the same major version as Docker Compose and Neon.

## Conventions

Follow [coding](docs/conventions/coding-convention.md), [branching](docs/conventions/branching-convention.md) and [commit](docs/conventions/commit-convention.md) conventions. In short:

- **Branches:** `keyword/issue-number-short-description`, lowercase, for example `fix/60-standings-tiebreaker`.
- **Commits:** `keyword: short description in the present tense`, using only the keywords listed in the commit convention.
- **Merging:** pull requests are squash-merged into `main`, with `(#NNN)` in the subject.
- The "Known Deviations in History" sections list past exceptions. They are not precedents to follow.

## Workflow and Approvals

1. **Investigate first.** Read the relevant implementation, tests and docs before proposing changes.
2. **Plan non-trivial changes** in Plan Mode. Identify the affected layers, dependencies, edge cases and tests needed.
3. **Ask** when the requirements or the architectural intent are unclear, instead of guessing.
4. **Branch.** Once the task is approved, you may create a local branch without separate approval:
   - Check the working tree and current branch first, and reuse an existing branch for the task where appropriate.
   - Follow the branching convention, using the task's GitHub issue number. Never invent an issue number. If there isn't one, ask.
5. **Keep changes focused** on the approved task. Avoid unrelated refactoring, dependency changes and formatting changes.
6. **Prefer existing patterns and utilities** over new abstractions.

**Never do these without explicit approval:**

- commit, push, merge or open a pull request
- delete branches, or discard or overwrite existing changes
- deploy, or create, close or edit GitHub issues

## Testing and Regression Prevention

Match the testing to what the change touches:

| Change                                                                                                | Required                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| ----------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Backend behaviour                                                                                     | Relevant unit tests                                                                                                                                                                                                                                                                                                                                                                                                                       |
| Repositories, models, queries, transactions, persistence, caching, refresh workflows or API contracts | Integration tests as well                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Migrations                                                                                            | The relevant tests, plus migration verification against a disposable local PostgreSQL database such as a throwaway container: `alembic upgrade head`, then, where `downgrade()` is implemented, `alembic downgrade -1` and `alembic upgrade head` again. Enum value additions have no-op downgrades. Never run destructive migration tests against an existing development database, including the Compose `db` volume, without approval. |
| Frontend behaviour                                                                                    | Relevant Vitest tests, plus type check and build where applicable                                                                                                                                                                                                                                                                                                                                                                         |
| Documentation only                                                                                    | No application tests, unless executable behaviour is also affected                                                                                                                                                                                                                                                                                                                                                                        |

- Run targeted tests while implementing, and the broader relevant suites before finishing.
- Run mutation or load tests when the change warrants it, not for every task.
- Do not reduce test coverage.
- **Never** change existing test assertions just to make failing tests pass, and never add mutation-tool disable comments to hide surviving mutants. When an approved requirement intentionally changes behaviour, update the affected expectations and give the reason for each change in the final report.
- Report failures that existed before your change separately from failures your change introduced.
- If Docker or another prerequisite is unavailable, report that the required tests could not be run. **Never** skip required verification silently, or claim that tests passed when they were not run successfully.
- Report work as **verified** only when every required check ran and passed. Otherwise report it as **implemented but unverified**, and list the checks that were blocked and why.

## Security and Operations (mandatory)

- Respect the permission rules in `.claude/settings.json`. Never modify agent permission settings (`.claude/`) without approval.
- Never read, print or commit secrets: `.env` files, tokens, keys or connection strings. The permission rules also block the `.env.example` templates. Learn variable names from `backend/app/core/config.py`, the frontend's `import.meta.env` usage and the README settings tables, and propose template changes for the maintainer to apply.
- **Prohibited without approval:**
  - deployed URLs, including the production `/api/v1/admin/*` refresh endpoints
  - the Neon database: no migrations, seeds or queries against it
  - live API-Football requests, including running the `database/` generators, which consume the API quota

  `backend/alembic/env.py` refuses Neon URLs only when `ENVIRONMENT=development`, so do not rely on that guard.

- **Permitted locally:**
  - the local stack and test suites
  - local databases (see the migration rule above)
  - exercising refresh services or endpoints with API-Football mocked, as the integration tests do by patching `football_get` in the refresh service module with `mocker.patch.object`
- Never change deployment or CI configuration without approval. That covers `.github/workflows/`, the Dockerfiles, `docker-compose.yaml`, and Render, Vercel or Neon settings.
- **Never rename CI jobs** without explicit approval. Every job in `ci.yml` is a required status check on `main`, so a rename must be coordinated with the maintainer's branch protection update.

## Documentation Maintenance

Update the documentation in the same task as the change that affects it:

| Change                             | Update                                                                                                                         |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Route, parameter or response shape | `docs/api/v1.md`, `backend/README.md`                                                                                          |
| Model or migration                 | `docs/database/schema.md`                                                                                                      |
| Setting or environment variable    | The settings table in `README.md` (or `frontend/README.md`), and propose the `.env.example` change for the maintainer to apply |
| Architectural decision             | A new ADR in `docs/decisions.md`. Annotate superseded ADRs; never rewrite them                                                 |
| Commands or setup steps            | The relevant README                                                                                                            |

Link to existing docs rather than copying their content. Do not add unverified commands or claims.

## Definition of Done

- [ ] The change matches the approved plan, and nothing outside its scope changed.
- [ ] Changed files are linted and formatted.
- [ ] The required tests from the testing table were run and pass, or the blocker is reported.
- [ ] Related documentation is updated.
- [ ] The final `git diff` (and any untracked files) has been reviewed against the approved scope for regressions, security concerns, unintended changes and missing tests.
- [ ] The final report covers: what changed, which checks ran and their results, pre-existing failures, assumptions, limitations, and decisions that need human review.
- [ ] The work is left uncommitted until the maintainer approves the commit.
