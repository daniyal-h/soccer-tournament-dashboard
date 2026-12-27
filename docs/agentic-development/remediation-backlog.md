# Remediation Backlog

Work deferred during agentic development onboarding (#183), prepared on 2026-12-21. Only items marked **Implemented** or **Resolved** have been implemented. Once an item has an issue, track it there and add the issue number to the index.

**Sources:**

- [Onboarding audit](onboarding-audit.md): `D-*` items, and `FR-*` items from the fresh-session review. `FR-*` evidence is in the audit and is not repeated here.
- [Testing baseline](testing-baseline.md): `F-*` items. F-1 is the same issue as D-15.
- `BL-*`: found while preparing this backlog.

`D-*` evidence was checked again at commit `3cc8cfa`. Corrections to the original drafts are noted in the item.

## Status Labels

| Status          | Meaning                                                                                     |
| --------------- | ------------------------------------------------------------------------------------------- |
| **Confirmed**   | The behaviour is wrong or contradicts a documented rule. Ready to scope                     |
| **Investigate** | The code is as described, but the failure or its impact is unproven. Reproduce it first     |
| **Improvement** | Verified technical debt or a design choice. Not a defect; doing nothing is a valid decision |
| **Implemented** | Changed and verified locally; resolved once the pending check in the item passes           |
| **Resolved**    | Fixed and verified. Kept for reference                                                      |

## Constraints for Every Item

The approval, testing and documentation rules in [CLAUDE.md](../../CLAUDE.md) apply. In particular:

- Do not rename or add environment variables, and keep Render, Vercel, Neon and CI/CD compatible.
- Keep CI job names unchanged, because all of them are required checks on `main`.
- CI, Dockerfile, Compose, staging and production changes or checks need explicit approval.

## Index

| Priority | ID         | Item                                                      | Status      | Theme | Issue |
| -------- | ---------- | --------------------------------------------------------- | ----------- | ----- | ----- |
| High     | FR-1, FR-3 | Final rankings and the refresh window                     | Implemented | 1     | #187  |
| High     | D-1        | CI type check covers no files                             | Resolved    | 2     | #184  |
| High     | CD-1       | CD reports success without verifying the deploy           | Resolved    | 2     | #184  |
| High     | D-2        | Rate-limit client IP and admin token comparison           | Resolved    | 3     | #186  |
| Medium   | D-4        | Team caches not invalidated on refresh                    | Implemented | 1     | #187  |
| Medium   | D-5        | Refresh rollback, overlap and stuck jobs                  | Implemented | 1     | #187  |
| Medium   | FR-4       | Schedule page does not poll during live matches           | Implemented | 1     | #187  |
| Medium   | BL-1       | README `SENTRY_DSN` sample stops the backend starting     | Resolved    | 4     | —     |
| Medium   | D-6        | Compose does not apply migrations                         | Resolved    | 4     | #188  |
| Medium   | D-8        | Integration tests never exercise migrations               | Resolved    | 4     | #188  |
| Low      | FR-2       | Squad refresh leaves player details stale in other caches | Implemented | 1     | #187  |
| Low      | D-15       | Local `format:check` fails on CRLF files                  | Resolved    | 2     | #184  |
| Low      | F-2        | ESLint scans the local coverage report                    | Resolved    | 2     | #184  |
| Low      | D-10       | Toolchain and version alignment                           | Resolved    | 2     | #184  |
| Low      | D-13       | Seeding duplicates and Windows-only seeding               | Resolved    | 4     | #188  |
| Low      | D-16       | `player_leaderboards.updated_at` has no trigger           | Resolved    | 4     | #188  |
| Low      | BL-2       | Two squad seed files fail, and seeding reports success    | Confirmed   | 4     | —     |
| Low      | D-3        | Frontend uses the wrong rate-limit error code             | Resolved    | 5     | #189  |
| Low      | D-7        | Error bodies outside the standard envelope                | Resolved    | 5     | #189  |
| Low      | D-14       | Frontend types not checked against backend schemas        | Resolved    | 5     | #189  |
| Low      | FR-5       | Test plan describes cache behaviour that does not exist   | Confirmed   | 6     | —     |
| Low      | D-9        | Old project name and placeholder web manifest             | Confirmed   | 6     | —     |
| Low      | D-11       | Frontend cleanup                                          | Improvement | 6     | —     |
| Low      | D-12       | Backend cleanup                                           | Improvement | 6     | —     |
| Low      | F-3        | Main JavaScript chunk is about 1.0 MB                     | Improvement | 6     | —     |

## Theme 1: Cache and Refresh Reliability

Start with FR-1, which the maintainer prioritized. D-4 and FR-2 share the invalidation code, so consider them together.

### FR-1 and FR-3: Final rankings and the refresh window (High, Implemented)

**Evidence:** audit [FR-1](onboarding-audit.md#fr-1-final-team-rankings-may-never-be-assigned-after-a-tournament-ends) and [FR-3](onboarding-audit.md#fr-3-margin_days-documentation-does-not-match-the-refresh-window). FR-1 is a suspected defect. FR-3, the `margin_days` documentation mismatch, is confirmed.

**Scope:**

1. Establish the cron-job.org run time, the server time zone, and whether past ranks came from the refresh or from seed files.
2. Reproduce with a test: a final finishes on `end_date`, and the rankings job first runs the next day.
3. If confirmed, decide how long after `end_date` each resource should stay refreshable. Include leaderboards, which share the cutoff.
4. Align the `margin_days` documentation with the chosen behaviour.

**Acceptance criteria:**

- [x] The investigation outcome is recorded, including if no defect is found.
- [x] If confirmed, a final finishing on `end_date` gets its ranks from the next daily run, covered by an integration test with a controlled date.
- [x] Tournaments well past their end date are still skipped, so API quota use stays bounded.
- [x] `docs/api/v1.md` describes the real window before and after the tournament.

**Investigation (#187, 2026-12-22):**

- The maintainer gave the cron-job.org run times: player leaderboards at 00:30 CDT and team rankings at 00:45 CDT (05:30 and 05:45 UTC). Both stopped after the 2026 World Cup.
- The final kicked off at 19:00 UTC on 2026-07-19, its `end_date`. The 07-19 runs came before kickoff. On 07-20 the UTC date was past `end_date`, so `get_refreshable_tournaments` dropped the tournament. By the code, the refresh could not assign the final ranks or fetch the final's statistics.
- The maintainer recalls the winner being shown correctly. A read-only query of production, run by the maintainer on 2026-12-22, shows the ranks did not come from the refresh:
  - Every rankings and leaderboards run from 07-18 to 07-21 succeeded. The runs on 07-18 and 07-19, while the tournament was in the window, took 4 to 9 seconds. The runs on 07-20 (05:30 and 05:45 UTC) and the off-schedule runs on 07-21 (06:41 UTC) took about 0.5 seconds, consistent with no tournament selected. `refresh_jobs` does not record which tournaments a run covered, so the durations are the evidence.
  - No rankings run started between the final (19:00 UTC on 07-19) and 07-20 05:45 UTC, the first run outside the window.
  - The final's match row was last updated at 07:06 UTC on 2026-07-21, after every refresh run and when matches were no longer refreshable. This matches the archived seed data added in #178 that day being applied.
  - All 48 teams now have final ranks (Spain 1, Argentina 2), which can only have come from the seed (`world-cup-2026/08-tournament-team-ranks.sql`).
- The final's player statistics were likewise never fetched by the leaderboards refresh; any final statistics in production came from the #178 seed data.
- An integration test with the World Cup dates and a 05:45 UTC clock reproduced the defect: the tournament was skipped.

**Implementation (#187, 2026-12-22):**

- Every tournament-based refresh includes a tournament until 1 day after `end_date` (`REFRESH_POST_END_GRACE_DAYS`), using the UTC date. `margin_days` still applies only before `start_date`. See [ADR 16](../decisions.md#16-refresh-window-and-failure-isolation).
- Integration tests with a controlled date: the rankings refresh assigns final ranks the day after `end_date`, leaderboards fetch only the tournament that ended the day before, and a tournament two days past its end is skipped. With the grace set to 0, these tests fail.
- `docs/api/v1.md` and `backend/README.md` describe the window.

Verified locally. Resolved once CI passes on the pull request.

### D-4: Team caches not invalidated on refresh (Medium, Implemented)

**Evidence:** `services/standings.py:130` clears only `standings:`, and `services/matches.py:108-109` clears only `matches:` and `bracket:`. Nothing clears `team_profile:` (built from standings) or `team_matches:` (built from matches), which contradicts the cache rule in CLAUDE.md. Staleness lasts until the TTL, 15 minutes during an active tournament.

**Scope:** clear both prefixes for the affected tournament after a successful write, using the existing `invalidate_cache_prefix`.

**Acceptance criteria:**

- [x] After a standings refresh, the next team profile read returns the new standings. The same holds for team matches after a matches refresh.
- [x] Other tournaments' entries are untouched, and a failed write clears nothing.
- [x] Integration tests cover each case.

**Implementation (#187, 2026-12-22):** `update_standings` also clears `team_profile:{tournament_id}:`, and `update_matches` also clears `team_matches:{tournament_id}:`, through a new `invalidate_cache_prefix` wrapper in the cache service. Both run after the write commits. The cases are covered in `tests/integration/test_dependent_cache_invalidation.py`, which fails against the old services. Verified locally. Resolved once CI passes on the pull request.

### D-5: Refresh rollback, overlap and stuck jobs (Medium, Implemented)

**Evidence:**

- `backend/app/` contains no `rollback` call, although the `refresh_*` services catch per-tournament exceptions and continue.
- Nothing prevents two runs of the same job overlapping, and match events run every minute.
- Nothing cleans up a job left `running` after a crash. `services/freshness/match_events.py` reports events as delayed while the latest job has no `finished_at`.
- Confirmed smaller mismatches: `refresh_match_events.py:119` reports a match count as `tournaments_checked`, and `RefreshFailure.season` is typed `str` but its caller accepts `None` (`utils/refresh_summary.py:8,36`).

**Scope:** first force a database error for one tournament in an integration test, to see whether later tournaments and the job record fail too. Then choose the smallest fix: roll back per tournament, expire stale running jobs, and add a per-job lock only if overlap is shown to cause harm.

**Acceptance criteria:**

- [x] A test shows that one tournament's database error leaves later tournaments refreshed and the job finalized.
- [x] A crashed run does not leave a permanent `running` job as the latest state.
- [x] A decision on overlapping runs is recorded, with a test if a guard is added.
- [x] The two smaller mismatches are fixed or explicitly accepted. Changing the summary field updates `docs/api/v1.md`.

**Investigation (#187, 2026-12-22):** an integration test made one tournament's standings break the `(tournament_id, team_id)` unique index. Every later database call in the run then failed with `PendingRollbackError`, including marking the job failed. The refresh raised (the endpoint returns 500) and the job stayed `running`. The defect is confirmed.

**Implementation (#187, 2026-12-22):**

- All six refresh services roll back after a failed tournament or match, and before marking a failed job. The five tournament refreshes share this loop through `run_tournament_refresh` (`services/refresh_runner.py`), which was extracted after SonarCloud flagged the loop as duplicated new code on PR #197. Match events keeps its own loop, which iterates over matches. `tests/integration/test_refresh_failure_isolation.py` covers the reproduction, and `tests/unit/services/test_refresh_rollback.py` covers every service. Both fail without the change.
- Starting a job marks jobs of the same name `running` for over 30 minutes as `failed` (`STALE_RUNNING_JOB_AFTER`), covered in `test_refresh_jobs_repo.py`. A crashed run can still stay `running` until the next run of that job starts.
- No lock against overlapping runs. The reasons are in [ADR 16](../decisions.md#16-refresh-window-and-failure-isolation).
- `RefreshFailure.season` is typed `str | None`. The match events summary keeps `tournaments_checked`, which counts matches; this is documented in `docs/api/v1.md` and the field is unchanged.
- The integration test session now uses `join_transaction_mode="create_savepoint"`, so a rollback keeps a test's seeded data. All integration tests pass with it.

Verified locally. Resolved once CI passes on the pull request.

### FR-4: Schedule page does not poll during live matches (Medium, Implemented)

**Evidence:** audit [FR-4](onboarding-audit.md#fr-4-schedule-page-does-not-poll-during-live-matches). The mismatch is confirmed; whether the code or the documentation should change is a maintainer decision.

**Scope:** decide the intended behaviour. If polling is wanted, follow the conditional `refetchInterval` pattern in `useMatchEvents.ts`.

**Acceptance criteria:**

- [x] If implemented, the page polls only while a live match exists and stops afterwards, covered by Vitest tests.
- [x] The README and user story match the behaviour either way.

**Implementation (#187, 2026-12-22):** the maintainer chose polling. `useMatches` refetches every 60 seconds (`AUTO_REFETCH_TIMES.matches`) while any match is live, following `useMatch.ts`. Five tests in `useMatches.test.ts` fail without the change. The README and user story already described this behaviour and are unchanged. Matches refresh every 5 minutes on the server, so most polls are served from the backend cache. Verified locally. Resolved once CI passes on the pull request.

### FR-2: Player details stale in other caches (Low, Implemented)

**Evidence:** audit [FR-2](onboarding-audit.md#fr-2-squad-refresh-updates-players-without-clearing-other-caches-that-contain-them).

**Scope:** check how often player details change, then either clear the dependent caches or accept the TTL.

**Acceptance criteria:**

- [x] The decision is recorded. If caches are cleared, integration tests cover leaderboards and match events. If the TTL is accepted, the exception is documented.

**Implementation (#187, 2026-12-22):** the maintainer chose to clear the caches. How often player details change was not measured. `update_team_players` also clears `player_leaderboard:{tournament_id}:` and the `match_events:{match_id}` entries of the tournament's matches, using a new multi-key delete. The integration tests check that the tournament's entries are cleared and that another tournament's leaderboard and other matches' events are kept.

**Limitation:** a player can appear in more than one tournament. Leaderboards and match events of *other* tournaments that show the same player keep their TTL. This was accepted because a squad refresh only covers active tournaments.

Verified locally. Resolved once CI passes on the pull request.

## Theme 2: CI and Tooling

### D-1: CI type check covers no files (High, Confirmed)

**Evidence:** `ci.yml:63` runs `npx tsc --noEmit`, but `frontend/tsconfig.json` has `"files": []`, so it checks 0 files. `tsconfig.app.json` covers 244 files in `src/`. Type errors are caught only by `tsc -b` in the Docker build job. The baseline found no errors in either project, so the fix should pass immediately.

**Scope:** replace the command with `npx tsc -p tsconfig.app.json --noEmit && npx tsc -p tsconfig.node.json --noEmit`. Keep the job name "Type check frontend".

**Acceptance criteria:**

- [x] The job passes on current code, and fails when a deliberate type error is added temporarily.
- [x] The required check on `main` still matches.
- [x] The CLAUDE.md note about the ineffective command is still accurate.

**Implementation (#184, 2026-12-21):** the job runs `npx tsc -p tsconfig.app.json --noEmit && npx tsc -p tsconfig.node.json --noEmit` (244 files in `src/`, plus `vite.config.ts`). Verified locally: it passes on current code and exits 2 on a deliberate type error. Resolved: CI on PR #191 (run 50928356646) ran the new command and passed.

### CD-1: CD reports success without verifying the deploy (High, Confirmed)

**Evidence:** `cd.yml` polled `/api/v1/health` straight after calling the deploy hook, so the old instance's answer passed the job before the new deploy was live, or when it failed. The hook deployed the branch tip rather than `github.sha`. `/api/v1/health` returns HTTP 200 with `"status": "error"` when a check fails, and `curl -sf` accepted that, in CD and in the CI smoke test. Production could be dispatched from any branch, with no link to a verified staging deploy.

**Implementation (#184, 2026-12-21):**

- `.github/scripts/render_deploy.py` deploys `github.sha` through the hook (once, never retried) and fails closed without a deploy ID. It follows the deploy through the Render API until `live`, checks the commit, and requires health status `ok`.
- Production must run from `main`, for a commit whose staging deploy job succeeded.
- Deploy runs are serialized per environment.
- The CI smoke test applies the migrations and requires health status `ok`.
- See [ADR 14](../decisions.md#14-backend-deploy-verification-render-api-with-staging-verified-promotion) and the README section "Backend Deployment Verification".

Verified locally with mocked HTTP only (120 tests). The smoke sequence was checked on throwaway containers: before migration, the old check passed on a `"status": "error"` body and the new check failed. **Resolved, verified live on 2026-12-21** for merge commit `7237df9`:

- Staging (CD run 50929673718): Render returned a deploy ID, the scoped key read the status, the deploy went live with the expected commit, and health reported `ok`.
- Production (CD run 50930370201): the staging precondition found run 50929673718, and the deploy was verified the same way.
- A production dispatch from a feature branch (run 50930308787) was rejected by the `Production` environment branch rule before any step ran.

Follow-up (#184): the script now flushes each log line as it is written, so progress shows while a deploy runs, and no longer prints the Render service ID.

### D-15: Local `format:check` fails on CRLF files (Low, Confirmed)

**Evidence:** baseline [F-1](testing-baseline.md#existing-failures-and-warnings). Only local line endings differ; CI is unaffected.

**Scope:** add a `.gitattributes` that keeps text files as LF, or set Prettier's `endOfLine`. Avoid a repository-wide content change.

**Acceptance criteria:**

- [x] `npm run format:check` passes on a fresh Windows checkout with `core.autocrlf=true`, and still passes in CI.
- [ ] The diff contains no unrelated renormalized files (verified), and PowerShell scripts still run (parse verified; seeding not re-run).

**Implementation (#184, 2026-12-21):** a root `.gitattributes` with `* text=auto eol=lf` and `*.ps1 text eol=crlf`. Verified on a fresh `core.autocrlf=true` clone:

- every text file is checked out with LF, and `.ps1` with CRLF
- renormalizing stages no content changes
- `format:check` and `ruff format --check` pass
- `seed-all.ps1` parses

Existing checkouts must check out their files again (see `frontend/README.md`, "Formatting"). Resolved: format checks passed in CI on PR #191 (run 50928356646). `seed-all.ps1` was checked to parse, not re-run.

### F-2: ESLint scans the local coverage report (Low, Confirmed)

**Evidence:** baseline [F-2](testing-baseline.md#existing-failures-and-warnings). `frontend/eslint.config.js` ignores only `dist`.

**Scope:** add `coverage` to `globalIgnores`.

**Acceptance criteria:**

- [x] `npm run lint` reports no warnings after a local coverage run, and still lints `src/`.

**Implementation (#184, 2026-12-21):** `globalIgnores(['dist', 'coverage'])`. Verified locally: there are no warnings with `coverage/` present, and a problem in a probe file under `src/` is still reported. Resolved: "Lint frontend" passed in CI on PR #191 (run 50928356646).

### D-10: Toolchain and version alignment (Low, Improvement)

**Evidence:**

- `backend/requirements.txt` is UTF-16 with a byte-order mark.
- Python is 3.12 in CI and 3.13 in `backend/Dockerfile`.
- `setup-node` is `@v5` in one CI job and `@v6` in the others. CI and `frontend/Dockerfile` use Node 20, while the baseline ran on Node 24, and no file pins a version.
- The SonarCloud action uses the floating ref `@master`.
- `frontend/Dockerfile` uses `npm install`, not `npm ci`.
- TypeScript `strict` is not enabled.

**Scope:** split into small changes. Treat `strict` as its own task, starting with a count of the errors it raises. Python and Dockerfile changes affect the Render image, so check them on staging with approval.

**Acceptance criteria:**

- [x] `requirements.txt` is UTF-8 and installs the same versions.
- [x] CI and Docker use the same Python version, and the Node version is pinned in one documented place.
- [x] The Sonar action uses a fixed version, and all required checks pass under their current names.
- [x] The frontend image installs from the lockfile.

**Implementation (#184, 2026-12-21), excluding `strict`, which stays a separate task:**

- `requirements.txt` is UTF-8 with the same 15 pins.
- CI uses Python 3.13, the same as `backend/Dockerfile`.
- `frontend/.nvmrc` pins Node 24, which CI reads through `node-version-file`. `engines.node: 24.x` in `frontend/package.json` sets the version for Vercel. `frontend/Dockerfile` uses `node:24-alpine` and `npm ci`, and every `setup-node` step is `@v6`.
- The Sonar action is pinned to `v5.0.0`, its final release; its `action.yml` is identical to `@master`.

Verified locally on Node 24, from a fresh checkout:

- `npm ci` leaves the lockfile unchanged
- lint, format check, both type checks, the 1,333 tests and the build pass
- both Docker images build

Resolved: CI on PR #191 (run 50928356646) ran on Node 24.24.0 and Python 3.13.18, built the frontend image from `node:24-alpine` with `npm ci`, and used Sonar `v5.0.0`. The Vercel preview built with `engines` 24.x.

## Theme 3: Security

### D-2: Rate-limit client IP and admin token comparison (High, Resolved)

**Evidence:** `middleware/rate_limit.py` keys every limit, including the 3/minute admin limit, on the first `X-Forwarded-For` value, which a client can set. `core/auth.py` compares the admin token with `!=`, which is not constant-time. Both facts are confirmed. Whether the limit can be bypassed depends on how Render's proxy sets the header.

**Scope:** with approval, send a forged header to staging and see which key is limited. Then use the address added by the trusted proxy, and compare tokens with `secrets.compare_digest`. The token change does not depend on the investigation.

**Acceptance criteria:**

- [x] Render's header behaviour is recorded.
- [x] A forged `X-Forwarded-For` does not give a client a new rate-limit bucket, and separate clients still get separate buckets behind the proxy.
- [x] Token comparison is constant-time, and valid, invalid and non-ASCII tokens are covered by unit tests.

**Investigation (#186, 2026-12-22):** a temporary log on staging recorded the proxy headers for requests with forged values, from two networks:

- Render keeps a client-supplied `X-Forwarded-For` and appends the real client, a Cloudflare edge address and Render's internal proxy. The old key, its first value, was forgeable on staging.
- `CF-Connecting-IP` always held the real client. Cloudflare rejected a request sending its own (error 1000) and replaced a forged `True-Client-IP`. `X-Real-IP` was absent and `Forwarded` passed through unchanged.
- The connecting address is Render's internal proxy, shared by all clients.

The investigation also found that failed admin authentication was never rate-limited: the token dependency rejected the request before slowapi's decorator counted it, and decorated routes skip the default limit.

**Implementation (#186, 2026-12-22):**

- The limiter keys on `CF-Connecting-IP`, counts IPv6 per /64 and falls back to the connecting address. See [ADR 15](../decisions.md#15-rate-limit-client-identity-cloudflares-cf-connecting-ip), including its limitations.
- The admin token is compared with `secrets.compare_digest` on bytes. Comparing `str` values would raise on non-ASCII input.
- Admin routes check their limit before the token (`enforce_route_limit`), so wrong or missing tokens count towards it.
- A missing `Authorization` header still returns `422` (D-7).

Verified locally with unit and integration tests. **Resolved, verified on staging on 2026-12-22** after PR #195 (`9d0eedd`) deployed to staging, using the non-production `/api/v1/rate-limit` route (5/minute):

- five requests returned `200`, and a sixth with a forged `X-Forwarded-For` returned `429` with code `RATE_LIMITED` (before the fix, a forged value gave a fresh bucket)
- a request from a second network, over a VPN, returned `200`, so separate clients still get separate buckets

The temporary proxy header log (#193) was removed in #194 before the fix was deployed.

## Theme 4: Environment, Database and Migrations

### BL-1: README `SENTRY_DSN` sample stops the backend starting (Medium, Resolved)

**Evidence:** the root README's sample had a comment after `SENTRY_DSN=`. python-dotenv returned the comment as the value, and the Sentry SDK rejected it with `BadDsn` when the app loaded.

**Resolution (2026-12-21):** the comment is on its own line in `README.md`, and the backend `.env.example` was updated as well. The app fails to load with the old sample's values and loads with the new ones. No README sample has a comment on the same line as a value.

### D-6: Compose does not apply migrations (Medium, Resolved)

**Evidence:** `docker-compose.yaml:30` overrides the Dockerfile command that runs `alembic upgrade head`. The README documents a manual step instead.

**Scope:** run the migration in the Compose command, or keep the manual step deliberately. Render uses the Dockerfile and is unaffected, but the required CI smoke test would start running migrations.

**Acceptance criteria:**

- [x] If changed, `docker compose up --build` on an empty volume gives a migrated schema, an already migrated volume still starts, and the CI smoke test passes.
- [x] The setup steps in the README and CLAUDE.md match.

**Implementation (#188, 2026-12-22):** the maintainer chose to apply migrations at startup. The Compose backend command is `sh -c "alembic upgrade head && uvicorn ... --reload"`, and the CI smoke test's separate "Apply database migrations" step is removed; the job name is unchanged. See [ADR 17](../decisions.md#17-migrations-applied-at-startup-and-tested-on-the-production-postgresql-version). Verified locally under a separate Compose project, so the normal volume was not touched: on an empty volume the backend ran every migration to head and `/api/v1/health` reported `ok`, and after a restart it started with no migration to run and reported `ok`. Resolved: CI on PR #198 (run 51228464104) ran without the separate migration step, and on the job's fresh database `/api/v1/health` reported `ok` for both the database and the cache check. The cache check queries `cache_entries`, which exists only after the migrations have run.

### D-8: Integration tests never exercise migrations (Medium, Resolved)

**Evidence:** `backend/tests/integration/conftest.py:21` builds the schema with `Base.metadata.create_all`, so migrations and `updated_at` triggers are untested. Tests use PostgreSQL 16 and Compose uses 18. The Neon version is unknown.

**Scope:** add a test that runs `alembic upgrade head` on an empty container and compares the result with the models. Align the PostgreSQL version once Neon's is known.

**Acceptance criteria:**

- [x] CI fails when a migration is broken or the models and migrations differ.
- [x] Test, Compose and Neon major versions match, or the difference is documented.

**Investigation (#188, 2026-12-22):** the maintainer ran `SELECT version()` on Neon: PostgreSQL 18.7. Running Alembic's `compare_metadata` against a migrated database found no existing difference between the models and the migrations. The only gap was D-16.

**Implementation (#188, 2026-12-22):**

- The integration `db_engine` fixture builds the schema with `alembic upgrade head` on `postgres:18`, so every integration test runs on the migrated schema, triggers included.
- `tests/integration/test_migrations.py` checks a single head, that the database is at head, that the migrated schema matches the models, and that every `updated_at` column has its trigger.
- Negative checks: a model column without a migration fails the drift test, and a migration with a broken trigger statement errors 126 of the 127 integration tests.
- Test, Compose and Neon all use PostgreSQL 18. See [ADR 17](../decisions.md#17-migrations-applied-at-startup-and-tested-on-the-production-postgresql-version), including what the drift check does not compare.

Verified locally. Resolved: "Backend tests" passed in CI on PR #198 (run 51228464104), running the integration tests on the migrated `postgres:18` schema.

### D-13: Seeding duplicates and Windows-only seeding (Low, Resolved)

**Evidence:** `seed-all.ps1` lists the 2026 `01-teams.sql` (lines 29 and 35) and `02-tournament-teams.sql` (lines 38 and 44) twice. Both files use `ON CONFLICT`, so this appears harmless. Seeding needs PowerShell and must run from the repository root.

**Scope:** remove the duplicates. Add a cross-platform entry point only if someone needs it.

**Acceptance criteria:**

- [x] Each file is listed once, and seeding an empty local database gives the same row counts as before.

**Implementation (#188, 2026-12-22):** the second `world-cup-2026/01-teams.sql` and `02-tournament-teams.sql` entries are removed. The first are kept so the insert order, and with it the generated IDs, is unchanged. The old and new scripts each seeded an empty, migrated PostgreSQL 18 database: the row counts of all nine seeded tables and a fingerprint of the team, tournament team, player and match IDs were identical. Both runs hit the same two errors, recorded as BL-2. Resolved on the local verification above, since CI does not run the seed script. CI on PR #198 (run 51228464104) passed.

No cross-platform entry point was added, since nobody has needed one. Seeding still needs PowerShell (`pwsh` on macOS and Linux) and the repository root as the working directory.

### D-16: `player_leaderboards.updated_at` has no trigger (Low, Resolved)

**Evidence:** the table has the column, but migration `17a038169c0d` adds no `set_updated_at` trigger, unlike the tables in `9041d854c954`. A refresh replaces the rows, so there is no visible effect today.

**Scope:** add the trigger in a new migration, or accept the difference, which `docs/database/schema.md` already documents.

**Acceptance criteria:**

- [x] The decision is recorded. If a migration is added, it is verified on a disposable database and `schema.md` is updated.

**Implementation (#188, 2026-12-22):** the maintainer chose to add the trigger, because `09-player-leaderboards.sql` updates existing rows (`ON CONFLICT ... DO UPDATE`) and left `updated_at` stale on re-seeding. Migration `b2c4e6f8a1d3` creates `trg_player_leaderboards_updated_at` with the existing `set_updated_at()`, and its downgrade drops it. On a disposable `postgres:18` container, `upgrade head`, `downgrade -1` and `upgrade head` all succeeded, and the trigger was present, absent and present again. Both trigger tests in `test_migrations.py` fail without the migration. `schema.md` is updated. Resolved: "Backend tests" passed in CI on PR #198 (run 51228464104), including both trigger tests, and the smoke test migrated a fresh database to head.

### BL-2: Two squad seed files fail, and seeding reports success (Low, Confirmed)

**Evidence:** found while verifying D-13 (2026-12-22), on an empty, migrated database and identically with the old and new seed lists:

- `africa-cup-of-nations-2025/06-team-players.sql` fails with a null `player_id`: 448 of its 652 rows look up a player `external_api_id` that no `05-players.sql` inserts. `club-world-cup-2025/06-team-players.sql` fails with a null `team_id`: 18 rows look up team `external_api_id` 2287, which no `01-teams.sql` inserts.
- Each file is one transaction, so neither tournament gets any squad rows.
- `seed-all.ps1` runs `psql` without `ON_ERROR_STOP`, so `psql` exits 0 and the script reports "All seed files applied successfully."

**Scope:** find the missing players or teams, or drop the rows that reference them, and stop seeding at the first SQL error. Check whether production has squads for these tournaments before deciding.

**Acceptance criteria:**

- [ ] Seeding an empty database gives squads for every tournament, and a failing SQL statement stops the script with an error.

## Theme 5: API Contract

### D-3: Frontend uses the wrong rate-limit error code (Low, Resolved)

**Evidence:** `frontend/src/api/client.ts:30` lists `TOO_MANY_REQUESTS` as a safe error code, but the backend sends `RATE_LIMITED` (`schemas/errors.py:42,67`). `apiErrorHelper.ts:32` already handles `RATE_LIMITED`, so the visible effect is small.

**Scope:** correct the code in `client.ts`.

**Acceptance criteria:**

- [x] A Vitest test covers a 429 response using the backend's real error body.

**Implementation (#189, 2026-12-27):** `SAFE_ERROR_CODES` in `client.ts` lists `RATE_LIMITED` instead of `TOO_MANY_REQUESTS`, so `ApiError` keeps the backend's rate-limit message. A `client.test.ts` case uses the exact body from `rate_limit_handler` and fails without the change. The message shown to users still comes from `apiErrorHelper.ts` and is unchanged. Verified locally. Resolved: CI on PR #199 (run 52188663722) passed on `f2f9327`.

### D-7: Error bodies outside the standard envelope (Low, Resolved)

**Evidence:** a missing `Authorization` header gives FastAPI's 422, because `core/auth.py` uses `Header(...)`. `get_db` raises a plain `HTTPException(503)`, and validation errors use `{"detail": [...]}`. `docs/api/v1.md` documents all of this.

**Scope:** decide whether to standardize. First check whether cron-job.org or Better Stack alerts depend on these responses.

**Acceptance criteria:**

- [x] If changed, each case returns the standard envelope and is tested, and `docs/api/v1.md` and the frontend error handling are updated.

**Implementation (#189, 2026-12-27):** the maintainer chose to standardize and keep the status codes, since monitors that check only the status are then unaffected. See [ADR 18](../decisions.md#18-one-error-envelope-for-every-error-response).

- `error_response` in `schemas/errors.py` builds every error body. New handlers cover `422` (`VALIDATION_ERROR`, naming the invalid parameters but not their values), `404` and `405` from routing (`NOT_FOUND`, `METHOD_NOT_ALLOWED`, keeping `Allow`) and unhandled exceptions (`500`, `INTERNAL_ERROR`).
- `get_db` raises the new `ServiceUnavailableError` (`503`, `SERVICE_UNAVAILABLE`), also for `/health`.
- A missing admin `Authorization` header still returns `422`, now in the envelope.
- `tests/unit/core/test_error_handlers.py` covers each case. Every case of the new behaviour fails against the old code. The standings integration test checks the `422` body on the migrated database.
- The frontend already reads the envelope. New codes fall through to the generic, retryable state; a `client.test.ts` case covers `503`.
- On a separate local Compose project (`-p matchtrack189`, removed afterwards), each case returned the envelope with its old status code, including `503` on `/tournaments` and `/health` with the database container stopped.

Verified locally. Resolved: CI on PR #199 (run 52188663722) passed on `f2f9327`, including the error handler and OpenAPI snapshot tests and the standings integration test on the migrated `postgres:18` schema.

### D-14: Frontend types not checked against backend schemas (Low, Resolved)

**Evidence:** `frontend/src/types/` and the guards in `frontend/src/api/` are written by hand to match `backend/app/schemas/`. Nothing checks that they agree.

**Scope:** compare generating types from the OpenAPI schema with adding a contract test, and choose the smaller option.

**Acceptance criteria:**

- [x] Renaming or removing a backend response field causes an automated check to fail.

**Implementation (#189, 2026-12-27):** the maintainer chose a committed OpenAPI snapshot tested against the existing guards, with no new dependency and no CI change. See [ADR 19](../decisions.md#19-api-contract-check-committed-openapi-snapshot-and-guard-tests) and [Contract Snapshot](../api/v1.md#contract-snapshot).

- `docs/api/openapi.json` is generated by `python -m app.openapi_snapshot`. `tests/unit/test_openapi_snapshot.py` fails when it is out of date.
- `frontend/src/api/contract.test.ts` builds samples with every declared field, covering every enum value and both sides of every nullable field. Each frontend API function must accept them, and each frontend-facing GET route must have a function requesting the documented path. `frontend/vitest.global-setup.ts` loads the snapshot.
- Negative check: renaming `TeamStandingsSummary.points` failed the snapshot test. After regenerating the snapshot, 20 contract cases for standings and team profile failed. The change was reverted.
- **Mismatch found:** `TeamProfileResponse.group` is nullable, but `isTeamProfileResponse` rejected `null`, so the profile of a team without a group failed to load. The maintainer chose to accept `null`. `TeamProfile.group` is `string | null`, and the header hides the group badge when it is `null`. In `teamsApi.test.ts`, `null` was removed from the "rejects invalid group" cases and an "accepts a null group" test was added. Whether production has teams without a group was not checked.

Verified locally. Resolved: CI on PR #199 (run 52188663722) passed on `f2f9327`, including the snapshot test in "Backend tests" and the contract test in "Frontend tests".

## Theme 6: Documentation and Cleanup

### FR-5: Test plan describes cache behaviour that does not exist (Low, Confirmed)

**Evidence:** audit [FR-5](onboarding-audit.md#fr-5-test-plan-describes-cache-behaviour-that-does-not-exist).

**Scope:** correct the stale-fallback, refresh-cooldown and cache-log entries in `docs/test-plan.md`.

**Acceptance criteria:**

- [ ] The test plan lists only behaviour that exists, or clearly marks planned items.

### D-9: Old project name and placeholder web manifest (Low, Confirmed)

**Evidence:** line 1 of `ci.yml` and `cd.yml` uses the old name. `frontend/public/site.webmanifest` still says "MyWebSite" and "MySite", and references two icon files that do not exist.

**Scope:** rename only the top-level workflow `name:` values. Correct the manifest names, and add the icons or remove the references.

**Acceptance criteria:**

- [ ] Job names are unchanged and all required checks still report.
- [ ] The manifest uses MatchTrack, and every referenced icon exists.

### D-11: Frontend cleanup (Low, Improvement)

**Evidence:**

- Leftover template files: `src/App.css`, still imported by `App.tsx`, and the unreferenced `hero.png`, `react.svg` and `vite.svg` in `src/assets/`.
- `TournamentTeamOptions` is defined in both `types/team.ts:16` and `types/tournamentTeam.ts:11`.
- `pages/Schedule.tsx:20` can render "for the the selected tournament".
- `TeamMatchStageAccordion.tsx:26` always passes the Teams route, so the "Back to" label can be wrong. The bracket's match cards pass no origin. Navigation itself works.
- The Standings page has no empty state.
- `playerLeadboardHelper.test.ts` is misspelled, and the `useTournament` error names `useTournamentContext`.

**Correction:** the original draft listed `ui/input-group`, `ui/input` and `ui/textarea` as unused. They are used through `ui/combobox`, so do not remove them.

**Scope:** fix the visible text, labels and empty state separately from file cleanup.

**Acceptance criteria:**

- [ ] Visible fixes have Vitest tests.
- [ ] Each removal is checked for references, and the build, type checks and tests pass.

### D-12: Backend cleanup (Low, Improvement)

**Evidence:**

- `BadRequestError`, `ConflictError` and `RateLimitedError` are never raised.
- `core/database.py:18` declares a `Base` that duplicates `models/base.py`.
- `httpx` is a runtime requirement that neither app nor test code imports directly. FastAPI's `TestClient` depends on it.
- `structlog` is never configured, and the health check's `degraded` status is never returned.
- `services/tournament_teams.py:74` uses `if cached:`, where other services use `is not None`.
- `database/utils/football_api_client.py` duplicates the backend's API client.

**Scope:** handle each item separately. Moving `httpx` changes the Render image, so confirm it is not needed at runtime first.

**Acceptance criteria:**

- [ ] Each item is removed, corrected or explicitly kept, with unit and integration tests passing.

### F-3: Main JavaScript chunk is about 1.0 MB (Low, Improvement)

**Evidence:** baseline [F-3](testing-baseline.md#existing-failures-and-warnings). The size is before compression, and no user impact has been measured.

**Scope:** measure load performance first. If it matters, split by route.

**Acceptance criteria:**

- [ ] The decision is based on a measurement. If split, the main chunk is smaller and every route still loads.

## Environment Templates

The maintainer updated the backend and frontend `.env.example` files on 2026-12-21. `database/.env.example` was already correct. The backend template allows both local frontend origins (ports 5173 and 3000), so it needs no CORS change for Docker.

When changing a template later:

- Keep comments on their own lines (see BL-1). `seed-all.ps1` also treats a comment after a value as part of the value.
- Include only backend keys defined in `backend/app/core/config.py`. Its settings use `extra="forbid"`, so an unknown key in the backend's settings file is rejected at startup.
