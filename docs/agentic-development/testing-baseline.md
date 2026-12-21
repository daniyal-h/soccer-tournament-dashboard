# Repository Verification Baseline (2026-12-21)

> **Historical snapshot.** This records the result of running the repository's checks once, on one machine, at one commit. It is not maintained. Use it to tell failures that already existed apart from failures introduced later. For how to run checks, see [CLAUDE.md](../../CLAUDE.md) and [docs/test-plan.md](../test-plan.md).

## Context

| Item            | Value                                                                                                                                                                    |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Date            | 2026-12-21. Checks 1–3 and 5–11 finished 08:07 UTC; check 4 ran later the same day, once Docker was started                                                              |
| Revision        | `6968cbf` on `chore/183-claude-code-setup` (#183), based on `main` `6773cbc` (v1.1.1). The hook test script was committed afterwards as `cd4ddb1`, with no other changes |
| Working tree    | Clean before and after the run. Only gitignored build and report output was written (`frontend/dist/`)                                                                   |
| Run by          | Claude Code (Opus 5.5), as the final stage of agentic development onboarding                                                                                             |
| Related records | [onboarding-audit.md](onboarding-audit.md) (finding IDs D-1 to D-16)                                                                                                     |

### Environment

| Tool                           | Version                                                        |
| ------------------------------ | -------------------------------------------------------------- |
| OS                             | Windows 11 Home 10.0.26300, commands run in Git Bash 5.2.37    |
| Git                            | 2.49.0.windows.1 (`core.autocrlf=true`)                        |
| Python                         | 3.13.0 in `backend/venv` (CI uses 3.12, see D-10)              |
| pytest / Ruff                  | 9.0.3 / 0.9.0                                                  |
| Node / npm                     | 24.13.0 / 11.6.2                                               |
| TypeScript / ESLint / Prettier | 6.0.3 / 10.10.0 / 3.9.6                                        |
| Vite / Vitest                  | 8.2.2 / 4.1.11                                                 |
| Docker                         | 29.5.2 (not running for the first run; started before check 4) |

### Safeguards

- Formatting was checked read-only. No formatter or lint fix was applied, and no failure was fixed.
- No application code, CI configuration or `.env*` file was read or changed.
- Backend tests ran with the CI test environment variables (dummy database URL, `API_FOOTBALL_API_KEY=test_api_key`, `ADMIN_TOKEN=test_token`), and `backend/tests/conftest.py` sets the same defaults. No production service was contacted and no API-Football quota was used.

## Results

| #   | Check                     | Command (working directory)                                 | Result                                  | Status                |
| --- | ------------------------- | ----------------------------------------------------------- | --------------------------------------- | --------------------- |
| 1   | Backend lint              | `ruff check .` (`backend/`)                                 | All checks passed                       | Passed                |
| 2   | Backend format            | `ruff format --check .` (`backend/`)                        | 149 files already formatted             | Passed                |
| 3   | Backend unit tests        | `python -m pytest tests/unit -q` (`backend/`, CI env)       | 500 passed                              | Passed                |
| 4   | Backend integration tests | `python -m pytest tests/integration` (`backend/`)           | 99 passed (PostgreSQL 16 testcontainer) | Passed                |
| 5   | Frontend lint             | `npm run lint` (`frontend/`)                                | 0 errors, 3 warnings (see F-2)          | Passed, with warnings |
| 6   | Frontend format           | `npm run format:check` (`frontend/`)                        | 2 files reported (see F-1)              | Failed                |
| 7   | TypeScript, app project   | `npx tsc -p tsconfig.app.json --noEmit` (`frontend/`)       | No errors                               | Passed                |
| 8   | TypeScript, node project  | `npx tsc -p tsconfig.node.json --noEmit` (`frontend/`)      | No errors                               | Passed                |
| 9   | Frontend tests            | `npx vitest run` (`frontend/`)                              | 99 files, 1,333 tests passed            | Passed                |
| 10  | Production build          | `npm run build` (`frontend/`)                               | Built; chunk-size warning (see F-3)     | Passed, with warnings |
| 11  | Formatting hook           | `bash .claude/hooks/test-format-edited-file.sh` (see below) | 17 of 17 passed                         | Passed                |

### Intentionally omitted

| Check                                          | Reason                                                                                 |
| ---------------------------------------------- | -------------------------------------------------------------------------------------- |
| `npx tsc --noEmit` (the CI type-check command) | Checks 0 files in this project (D-1). Checks 7 and 8 replace it                        |
| Backend coverage run (`pytest --cov`)          | Coverage percentage not part of this baseline; the tests themselves are checks 3 and 4 |
| Frontend coverage (`npm run test:coverage`)    | Same tests as check 9; coverage percentage not part of this baseline                   |
| Mutation tests (mutmut, Stryker)               | Out of scope for this baseline                                                         |
| Load tests (k6)                                | Out of scope for this baseline                                                         |
| Docker build and smoke test                    | Not part of the requested checks; the production build is check 10                     |
| Dependency audits (`pip-audit`, `npm audit`)   | Query external vulnerability services; results change over time without code changes   |
| SonarCloud scan                                | Runs only in CI                                                                        |

### Formatting hook tests

[`.claude/hooks/test-format-edited-file.sh`](../../.claude/hooks/test-format-edited-file.sh) runs the hook directly with synthetic hook input, using temporary files whose paths contain spaces, and deletes them afterwards.

| Case                                                                 | Expected                                        | Result |
| -------------------------------------------------------------------- | ----------------------------------------------- | ------ |
| Backend `.py` and frontend `.ts` with style faults                   | Formatted by Ruff / Prettier, exit 0            | Passed |
| File outside `backend/` and `frontend/` (`CLAUDE.md`)                | Unchanged, exit 0                               | Passed |
| Protected path (`backend/.env`)                                      | Skipped with no output, exit 0                  | Passed |
| Ruff and Prettier unavailable (`FORMAT_HOOK_*` set to missing paths) | Exit 0, warning that the file was NOT formatted | Passed |
| Python and TSX syntax errors                                         | Exit 2, error on stderr, file left as written   | Passed |

## Existing Failures and Warnings

These existed before any change measured against this baseline.

| ID  | Finding                                                                                                                                                                                                                                                                      | Scope                                         | Related audit item    |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------- | --------------------- |
| F-1 | `format:check` reports `src/components/layout/Navbar.tsx` and `Navbar.test.tsx`. `git ls-files --eol` shows LF in the index and CRLF in the working copy, and LF copies of both files pass Prettier. The content is correctly formatted; only the local line endings differ. | Local Windows checkout only; CI checks out LF | D-15                  |
| F-2 | ESLint warns "Unused eslint-disable directive" in three files under `frontend/coverage/lcov-report/`. That folder is a gitignored report from an earlier local coverage run, and ESLint does not ignore it.                                                                  | Local only; absent from a fresh CI checkout   | New, not in the audit |
| F-3 | Vite warns that a chunk exceeds 500 kB after minification. The largest is `dist/assets/index-*.js` at about 1.0 MB.                                                                                                                                                          | Build warning, not a failure                  | New, not in the audit |

Also relevant:

- **D-1:** checks 7 and 8 found no type errors, so the ineffective CI type-check command is not currently hiding any.
- **D-8:** the integration tests build their schema with `Base.metadata.create_all`, not Alembic, so check 4 does not verify the migrations.
