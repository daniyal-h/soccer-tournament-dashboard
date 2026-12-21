# Repository Onboarding Audit (2026-12-20)

> **Historical snapshot.** This document records what an onboarding audit found on one date, against one commit. It is not maintained and will drift from the code. For the current state, use the READMEs, `docs/api/v1.md`, `docs/database/schema.md` and `docs/decisions.md`.
>
> Findings from a later fresh-session review are recorded separately under [Follow-up Findings](#follow-up-findings-fresh-session-review-2026-12-21). The sections before it are unchanged.

## Audit Details

| Item            | Value                                                                                      |
| --------------- | ------------------------------------------------------------------------------------------ |
| Audit date      | 2026-12-20                                                                                 |
| Baseline commit | `6773cbc` (`main`, tag `v1.1.1`)                                                           |
| Audit branch    | `chore/183-claude-code-setup` (first commit `594f1ce` adds only `.claude/settings.json`)   |
| Tracking issue  | #183                                                                                       |
| Performed by    | Claude Code (Opus 5.5), with maintainer review after each batch                            |
| Purpose         | Correct the documentation before writing agent guidance (`CLAUDE.md`), and record findings |

## Method

1. **Read-only exploration** in four parallel passes: backend, frontend, infrastructure and CI, and documentation and conventions. No files were changed during this phase.
2. **Spot checks** of the key claims, run directly: `grep` against routers, models and settings; `git log` for history, branch and commit names; `npx tsc --listFilesOnly`; file encoding checks; reading the committed mutation and load-test reports.
3. **Maintainer confirmation** for facts that the repository cannot show: the database host, the external scheduler and its cadences, branch protection, and the reasons behind superseded decisions.
4. **Remediation in reviewed batches.** Each batch was one commit, approved by the maintainer before committing.

**Constraints applied during the audit:**

- The existing application configuration is the source of truth for environment variables. Documentation was changed to match the code, never the reverse.
- No `.env*` file was read or edited. Changes to `.env.example` were written up as proposals for the maintainer to apply.
- No environment variable was renamed, and no new setting was made required. Render, Vercel, Neon and CI/CD configuration was not touched.
- Implementation changes were limited to the displayed project name.
- Historical decisions were annotated, not rewritten.
- Differences between the docs and the code were not assumed to be code defects. Code and CI findings were deferred as candidates to investigate.

## Confidence Labels

| Label                                     | Meaning                                                                                    |
| ----------------------------------------- | ------------------------------------------------------------------------------------------ |
| **Verified discrepancy**                  | Documentation shown to be wrong by reading the code or running a command                   |
| **Verified observation, candidate issue** | A fact about the code that was confirmed; whether it is a defect still needs investigation |
| **Needs investigation**                   | Inferred, or depends on something outside the repository                                   |
| **Confirmed by maintainer**               | A fact outside the repository, stated by the maintainer during the audit                   |

## Summary of Findings

**Backend.** The layering (routers → services → repositories), the `AppError` error envelope and the PostgreSQL cache-aside design are consistent and deliberate. The documentation had drifted from them: the backend README and `docs/api/v1.md` listed routes that do not exist (`GET /tournaments/{id}`, `refresh-player-data`), omitted `refresh-team-rankings`, gave the `refresh-matches` `margin_days` default as 7 instead of 14 (`backend/app/constants/external_apis.py`), and described a stale-cache fallback that the code does not implement (`backend/app/api/v1/services/cache.py` treats an expired entry as a miss).

**Frontend.** The code matches its architecture: a shared `useApiQuery` hook over TanStack Query, and runtime type guards on API responses. The README documented an unused `VITE_ENABLE_BRACKET` flag and a manual `Sentry.captureException` pattern that the code does not use.

**Infrastructure and CI.** The root README's setup steps did not work as written:

- They named the environment variable `API_FOOTBALL_KEY`, but `backend/app/core/config.py` requires `API_FOOTBALL_API_KEY`.
- The Docker quick start never ran migrations: `docker-compose.yaml` overrides the Dockerfile CMD that runs `alembic upgrade head`.
- The test commands ran inside a container image that has no dev dependencies.

Separately, the required "Type check frontend" CI job runs `npx tsc --noEmit` against a solution-style `tsconfig.json` with `"files": []`, and checks 0 files (deferred as D-1).

**Documentation and conventions.**

- The coding convention described Black with single quotes and async handlers wrapped in try/except. The code uses Ruff with double quotes, sync handlers and a central error handler.
- The branch and commit conventions did not cover keywords that were in regular use (`ui`, `subtask`, `user-story`).
- Several ADRs described decisions that were later replaced (search, Render PostgreSQL, stale-cache fallback, the GitHub Actions refresh cron) with no annotation.

**Quantitative claims** were checked against the committed reports before they were rewritten:

| Report                                 | Score  | Detail                                               | Date       |
| -------------------------------------- | ------ | ---------------------------------------------------- | ---------- |
| `backend/reports/mutation-testing.md`  | 98.42% | 2,298 of 2,335 mutants killed                        | 2026-06-24 |
| `frontend/reports/mutation-testing.md` | 98.5%  | 2,476 of 2,514 non-ignored mutants (2,641 generated) | 2026-06-28 |

## Documentation Discrepancies and Resolution

All "Resolved" commits are on `chore/183-claude-code-setup`.

### P0: Broken setup or wrong facts

| ID   | Location                                 | Discrepancy                                                                                     | Confidence                                               | Status                                                             |
| ---- | ---------------------------------------- | ----------------------------------------------------------------------------------------------- | -------------------------------------------------------- | ------------------------------------------------------------------ |
| P0-1 | `README.md`, env examples                | `API_FOOTBALL_KEY` instead of `API_FOOTBALL_API_KEY` (`config.py`)                              | Verified discrepancy                                     | Resolved in `a1ebf9a`                                              |
| P0-2 | `README.md`, Docker env example          | `ALLOWED_ORIGINS` not documented; default allows only `:5173`, Compose frontend runs on `:3000` | Verified discrepancy; CORS failure needs investigation   | Resolved in `a1ebf9a` (documented as an existing optional setting) |
| P0-3 | `README.md`, Docker quick start          | No migration step before seeding                                                                | Verified discrepancy                                     | Resolved in `a1ebf9a` (manual step); code fix deferred as D-6      |
| P0-4 | `README.md`, testing                     | Tests and mutmut run in a container without dev dependencies                                    | Verified discrepancy                                     | Resolved in `a1ebf9a` (host commands)                              |
| P0-5 | `.github/workflows/ci.yml`, `type-check` | Type check covers 0 files                                                                       | Verified observation, candidate issue                    | Deferred as D-1                                                    |
| P0-6 | `rate_limit.py`, `auth.py`               | Spoofable rate-limit key; non-constant-time token comparison                                    | Verified observation; exploitability needs investigation | Deferred as D-2                                                    |

### P1: Stale documentation

| ID    | Location                                | Discrepancy                                                                                     | Confidence           | Status                |
| ----- | --------------------------------------- | ----------------------------------------------------------------------------------------------- | -------------------- | --------------------- |
| P1-1  | `docs/api/v1.md`, admin endpoints       | Nonexistent `refresh-player-data`; missing `refresh-team-rankings`; wrong `margin_days` default | Verified discrepancy | Resolved in `72dfbc4` |
| P1-2  | `backend/README.md`, endpoint list      | Nonexistent and malformed routes; missing `/teams`                                              | Verified discrepancy | Resolved in `72dfbc4` |
| P1-3  | `docs/conventions/coding-convention.md` | Black and single quotes instead of Ruff and double quotes                                       | Verified discrepancy | Resolved in `3559c94` |
| P1-4  | `docs/conventions/coding-convention.md` | Async handlers with try/except instead of sync handlers and `AppError`                          | Verified discrepancy | Resolved in `3559c94` |
| P1-5  | `README.md`, team profile               | FIFA ranking and search results described; neither exists                                       | Verified discrepancy | Resolved in `a1ebf9a` |
| P1-6  | `backend/README.md`, rate limits        | Search endpoint limit and debouncing described; search was removed in #170                      | Verified discrepancy | Resolved in `72dfbc4` |
| P1-7  | `backend/README.md`, caching            | Stale-cache fallback described; expired entries are misses                                      | Verified discrepancy | Resolved in `72dfbc4` |
| P1-8  | `docs/database/schema.md`               | Stale enums and missing columns compared with `backend/app/models/`                             | Verified discrepancy | Resolved in `57c2252` |
| P1-9  | `README.md`, scheduled refresh          | Missing team rankings; endpoint names wrong; scheduler unnamed                                  | Verified discrepancy | Resolved in `a1ebf9a` |
| P1-10 | `frontend/README.md`, Sentry            | Manual `captureException` described; not used                                                   | Verified discrepancy | Resolved in `57c2252` |

### P2: Smaller inconsistencies

| Item                                                                                                | Status                                                                                                                  |
| --------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `docker-compose.yml` instead of `docker-compose.yaml`                                               | Resolved in `a1ebf9a`, `72dfbc4`                                                                                        |
| Nonexistent folders in trees (`database/scripts/refresh/`, `static/static/`, `load-tests/matches/`) | Resolved in `a1ebf9a`, `57c2252`                                                                                        |
| Generator output names in `database/README.md`                                                      | Resolved in `57c2252`                                                                                                   |
| Load-test filename and tree, `alembic init` note, `pip freeze` encoding tip in `backend/README.md`  | Resolved in `72dfbc4`                                                                                                   |
| `VITE_ENABLE_BRACKET` and env var list in `frontend/README.md`; Stryker report path                 | Resolved in `57c2252`                                                                                                   |
| Mutation score wording in `README.md`; Standings and Schedule rows in the test plan                 | Resolved in `a1ebf9a`, `57c2252`                                                                                        |
| Old project name in documentation headers                                                           | Resolved across the documentation commits                                                                               |
| Old project name in `frontend/index.html` and `backend/app/main.py` (display text only)             | Resolved in `ebff47a`                                                                                                   |
| Branch and commit conventions vs history                                                            | Resolved in `3559c94`: `ui`, `subtask` and `user-story` adopted; other forms listed under "Known Deviations in History" |
| `.env.example` templates (contents not read)                                                        | Proposed for manual application by the maintainer                                                                       |

### Historical: superseded decisions

| ID  | Location                            | Original decision                                      | Status                                                                   |
| --- | ----------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------------------ |
| H-1 | `docs/decisions.md` ADR 2           | `tsvector` full-text search for Global Search          | Annotated as historical in `c7fe177`: search dropped in #170             |
| H-2 | `docs/decisions.md` ADR 4           | Render-managed PostgreSQL                              | Annotated in `c7fe177`: database moved to Neon (confirmed by maintainer) |
| H-3 | `docs/decisions.md` ADR 6           | Cache API-Football responses with stale fallback       | Annotated in `c7fe177`: cache holds database-derived payloads            |
| H-4 | `docs/decisions.md` ADR 7           | GitHub Actions cron for data refresh                   | Superseded by new ADR 13 in `c7fe177`                                    |
| H-5 | `docs/pre-development-checklist.md` | Pre-development plans (Black, Render PostgreSQL, cron) | Annotated in `c7fe177` as a pre-development snapshot                     |
| H-6 | `docs/user-stories/`, `*/reports/`  | Dated records                                          | No change needed                                                         |

**ADR 13** records the refresh design: six authenticated admin endpoints (Bearer `ADMIN_TOKEN`, 3 requests per minute) triggered by an external HTTP scheduler. The current provider is cron-job.org, but the design does not depend on it. The GitHub Actions schedule was dropped because, in a test on a 5-minute schedule, it ran only three times in ten hours (confirmed by maintainer).

## Deferred Implementation Issues and Technical Debt

These are candidates for investigation, not confirmed defects. Each was drafted as a GitHub issue with what was observed, what to confirm, possible fixes and a compatibility note. None has been filed yet. Fill in the issue column when they are.

**Shared constraints for any fix:**

- Do not rename or add environment variables.
- Keep the Render, Vercel, Neon and CI/CD configuration compatible.
- Do not rename CI job names. All eight `ci.yml` job names are required status checks on `main`.

| ID   | Title                                                                                                                                 | Priority | Confidence                                               | Compatibility note                                   | GitHub issue |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------- | -------- | -------------------------------------------------------- | ---------------------------------------------------- | ------------ |
| D-1  | Required "Type check frontend" CI job type-checks no files                                                                            | High     | Verified observation, candidate issue                    | CI only; keep the job name                           | —            |
| D-2  | Rate-limit client IP and admin token comparison hardening                                                                             | High     | Verified observation; exploitability needs investigation | Start command in the Render image; verify on staging | —            |
| D-5  | Refresh job error handling, concurrency and stuck jobs                                                                                | Medium   | Verified observation; failure modes need investigation   | Backend only                                         | —            |
| D-4  | Team profile and team matches caches not invalidated on refresh                                                                       | Medium   | Verified observation, candidate issue                    | Backend only                                         | —            |
| D-6  | Docker Compose backend does not apply migrations                                                                                      | Medium   | Verified observation, candidate issue                    | Affects the required CI smoke test, not Render       | —            |
| D-8  | Integration tests build the schema without Alembic; PostgreSQL 16 vs 18                                                               | Medium   | Verified observation, candidate issue                    | Tests only; Neon version unchecked                   | —            |
| D-3  | Frontend safe-error list uses `TOO_MANY_REQUESTS`, backend sends `RATE_LIMITED`                                                       | Low      | Verified observation, candidate issue                    | Frontend only                                        | —            |
| D-7  | Non-envelope error bodies for 422 (missing auth header) and 503                                                                       | Low      | Verified observation, candidate issue                    | Check cron-job.org alert settings                    | —            |
| D-10 | Toolchain alignment (UTF-16 `requirements.txt`, Python 3.12 vs 3.13, `setup-node` versions, Sonar `@master`, `npm install`, `strict`) | Low      | Verified observation, candidate issue                    | Render image and a required check                    | —            |
| D-15 | Local `format:check` fails on Windows due to CRLF line endings                                                                        | Low      | Verified observation, candidate issue                    | Local tooling only                                   | —            |
| D-9  | Old project name in workflow names; placeholder web manifest                                                                          | Low      | Verified observation, candidate issue                    | Rename workflow `name:` only, not job names          | —            |
| D-11 | Frontend cleanup candidates                                                                                                           | Low      | Verified observation (exploration pass)                  | Frontend only                                        | —            |
| D-12 | Backend cleanup candidates                                                                                                            | Low      | Verified observation (exploration pass)                  | Moving `httpx` changes the Render image              | —            |
| D-13 | Seeding script duplicates; PowerShell-only seeding                                                                                    | Low      | Verified observation, candidate issue                    | Affects the Neon seeding procedure                   | —            |
| D-14 | No automated check of frontend types against backend schemas                                                                          | Low      | Verified observation, candidate issue                    | Build and CI only                                    | —            |
| D-16 | `player_leaderboards.updated_at` has no trigger                                                                                       | Low      | Verified observation, candidate issue                    | A migration applied to Neon on the next deploy       | —            |

## Facts Confirmed by the Maintainer

These could not be verified from the repository:

- The production database is Neon PostgreSQL. It was chosen because its free tier does not expire, unlike a free Render PostgreSQL database.
- Data refresh is triggered by cron-job.org: match events every minute, matches every 5 minutes, standings hourly, and team squads, player leaderboards and team rankings daily.
- The GitHub Actions refresh workflow was halted because it was unreliable.
- All eight `ci.yml` jobs are required status checks on `main`.

## Open Questions

These remained unanswered at the time of the audit:

- How Render's proxy sets `X-Forwarded-For`, which decides whether D-2 is exploitable.
- Whether the `tsc -b` inside the frontend Docker build was meant to be the type gate (D-1).
- Whether the Compose frontend on `:3000` actually fails CORS with the default `ALLOWED_ORIGINS` (assumed from the browser's CORS rules; not tested).
- Whether a database error during one tournament's refresh causes a `PendingRollbackError` for the rest of the run (D-5).
- Which PostgreSQL version Neon runs (D-8).
- What the `.env.example` files contain, and whether `VITE_ENABLE_BRACKET` is still set in the Vercel project.
- Whether cron-job.org alerting depends on specific status codes (D-7).

## Follow-up Findings: Fresh-Session Review (2026-12-21)

These findings were **not part of the original audit**. They come from a repository comprehension review run in a new Claude Code session, at commit `a534797` on `chore/183-claude-code-setup`. The review was read-only: findings come from reading code and docs, and none was reproduced by running the application. Line numbers refer to that commit. No fixes have been made and no GitHub issues filed.

Each finding is classified as one of:

- **Verified discrepancy:** the documentation and the code disagree, confirmed by reading both.
- **Suspected defect:** the code behaviour cited was confirmed by reading, but whether it causes a failure in practice needs investigation.

| ID   | Finding                                                                       | Classification       | Priority                                                   |
| ---- | ----------------------------------------------------------------------------- | -------------------- | ---------------------------------------------------------- |
| FR-1 | Final team rankings may never be assigned after a tournament ends             | Suspected defect     | **Prioritized** for the cache and refresh reliability work |
| FR-2 | Squad refresh updates players without clearing other caches that contain them | Suspected defect     | Low                                                        |
| FR-3 | `margin_days` documentation does not match the refresh window                 | Verified discrepancy | Low                                                        |
| FR-4 | Schedule page does not poll during live matches                               | Verified discrepancy | Medium                                                     |
| FR-5 | Test plan describes cache behaviour that does not exist                       | Verified discrepancy | Low                                                        |

### FR-1: Final team rankings may never be assigned after a tournament ends

**Classification:** Suspected defect. The maintainer has prioritized this for investigation during the future cache and refresh reliability remediation work, alongside D-4 and D-5.

**Code references:**

- `backend/app/api/v1/repositories/tournaments.py:24` selects only tournaments with `end_date >= today`.
- `backend/app/api/v1/services/refresh_team_rankings.py:365` uses that query with `margin_days=0`, and the endpoint (`backend/app/api/v1/routers/admin.py:61`) takes no parameter to override it.
- `backend/app/api/v1/services/refresh_team_rankings.py:220` assigns numeric ranks only once the stored final is finished.
- `README.md:272` lists the job as daily. The time of day is not recorded in the repository.
- In the seed data, the 2026 World Cup `end_date` is 2026-07-19 (`database/scripts/seeds/static/global/tournaments.sql`), and its final kicked off that day at 19:00 UTC and went to extra time (`world-cup-2026/04-matches.sql:124`).

**Why it may fail:** the rankings job must run after the final's result is stored but before `end_date` passes. If the server clock is UTC, that left roughly two hours for the 2026 final. A daily job scheduled at any other time would miss it, and calling the endpoint later would skip the tournament.

**Potential impact:**

- `final_rank` stays null, so the Teams page shows the stage reached instead of the final rank (`frontend/src/components/tournamentTeams/TeamCard.tsx:19`).
- The Teams page keeps polling every 5 minutes (`frontend/src/hooks/useTournamentTeams.ts:22`), and its cache keeps a 1-hour TTL instead of 7 days (`backend/app/utils/cache_helper.py:192`).
- Player leaderboards have the same cutoff and a daily cadence (`backend/app/api/v1/services/refresh_player_leaderboards.py:137`), so they may miss statistics from the final. The other tournament-based refreshes share the cutoff but run more often, except team squads.

**To investigate:** the cron-job.org run time, the server time zone, whether API-Football has final statistics before the cutoff, and whether past tournaments got their ranks from the refresh or from seed files (`08-tournament-team-ranks.sql`), which could hide the problem.

### FR-2: Squad refresh updates players without clearing other caches that contain them

**Classification:** Suspected defect. Related to D-4, but affects different caches.

**Code references:**

- `backend/app/api/v1/services/team_players.py:32` upserts shared `players` rows (name, photo, nationality, height and so on), then line 58 clears only `team_squad:{tournament_id}:*`.
- Cached leaderboards and match events embed player details (`backend/app/schemas/player_leaderboards.py`, `backend/app/schemas/match_events.py`).

**Potential impact:** a changed player name or photo can appear on the squad page while leaderboards and match events still show the old value. Staleness is limited by the TTL: 15 minutes for leaderboards of an active tournament, 1 day for events of a finished match, and up to 7 days for a finished tournament's leaderboards. Scores and statistics are not affected.

**To investigate:** how often player details change in practice, and whether the CLAUDE.md rule on dependent caches should cover this case or the TTL is acceptable.

### FR-3: `margin_days` documentation does not match the refresh window

**Classification:** Verified discrepancy.

**Code references:**

- `docs/api/v1.md:146-148` describes `margin_days` as "Days around tournament dates to include".
- `backend/app/api/v1/repositories/tournaments.py:23-24` applies the margin only before `start_date`. Nothing extends the window past `end_date`.

**Potential impact:** an operator could expect `margin_days` to refresh a tournament that has just ended. The call succeeds but silently leaves that tournament out. Whether the documentation or the query reflects the intended behaviour should be decided together with FR-1.

### FR-4: Schedule page does not poll during live matches

**Classification:** Verified discrepancy. Whether to change the code or the documentation is a maintainer decision.

**Code references:**

- `docs/user-stories/match-schedule-and-details.md:66` requires match data to auto-refresh while a live match exists, and `README.md:82` describes live matches auto-refreshing.
- `frontend/src/hooks/useMatches.ts:11` sets no `refetchInterval`. Polling exists only for match details, match events and tournament teams (`useMatch.ts:13`, `useMatchEvents.ts:16`, `useTournamentTeams.ts:15`).

**Potential impact:** scores on a schedule page left open can go out of date during live matches. Data still refreshes when it is stale (after 5 minutes) and the page is reopened or the window regains focus.

### FR-5: Test plan describes cache behaviour that does not exist

**Classification:** Verified discrepancy. P1-7 corrected the same stale-fallback claim in `backend/README.md`, but not here.

**Code references:**

- `docs/test-plan.md:46` and `:341` list stale fallback, but `backend/app/api/v1/services/cache.py:13` treats an expired entry as a miss.
- `docs/test-plan.md:343` lists refresh cooldown behaviour, but no cooldown exists in `backend/app/`. The only limit is the 3/minute rate limit in `backend/app/api/v1/routers/admin.py`.
- `docs/test-plan.md:326` lists cache hit, miss and stale logs, but the backend does not log cache activity.

**Potential impact:** the plan suggests test coverage and logging that do not exist, which could mislead someone planning tests or diagnosing a cache problem. Runtime behaviour is not affected.

### Original findings confirmed again

The review also reached these existing findings independently. They are not new, and their entries above are unchanged.

- **D-4:** the standings refresh clears only `standings` (`backend/app/api/v1/services/standings.py:130`), and the matches refresh clears only `matches` and `bracket` (`backend/app/api/v1/services/matches.py:108-109`). Neither clears `team_profile` or `team_matches`.
- **D-5:** the refresh loops catch exceptions without rolling back the session (for example `backend/app/api/v1/services/refresh_matches.py:143`), and `backend/app/` contains no `rollback` call. The effect on later tournaments in the same run is still untested.
