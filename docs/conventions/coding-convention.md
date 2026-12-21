# Coding Style Guidelines

This document outlines the coding style and formatting conventions for this project. Consistency across the frontend and backend makes the codebase easier to read, review, and maintain.

---

## 1. Naming Conventions

### Frontend (TypeScript)

- **Variables and functions:** Use `camelCase` (e.g., `matchDate`, `fetchStandings()`)
- **Boolean variables:** Prefix with `is`, `has`, or `should` (e.g., `isLoading`, `hasError`)
- **Constants:** Use `UPPER_SNAKE_CASE` for global or environment constants (e.g., `API_BASE_URL`)
- **Classes and types:** Use `PascalCase` for TypeScript interfaces, types, and class names (e.g., `MatchCard`, `TeamProfile`)
- **React components:** Use `PascalCase` for all component names and their files (e.g., `GroupCard.tsx`, `MatchSchedule.tsx`)
- **Custom hooks:** Must start with the `use` prefix (e.g., `useTournament`, `useDebounce`)

### Backend (Python)

- **Variables and functions:** Use `snake_case` (e.g., `match_date`, `fetch_standings()`)
- **Boolean variables:** Prefix with `is_`, `has_`, or `should_` (e.g., `is_cached`, `has_error`)
- **Constants:** Use `UPPER_SNAKE_CASE` (e.g., `API_BASE_URL`, `CACHE_TTL_SECONDS`)
- **Classes and models:** Use `PascalCase` (e.g., `MatchService`, `TeamRepository`)
- **Private methods:** Prefix with a single underscore (e.g., `_build_query()`)

---

## 2. Formatting and Syntax

### Frontend (TypeScript)

Formatting is enforced by Prettier: it runs on save through the workspace editor settings, and CI checks it with `npm run format:check`. Configuration lives in `frontend/.prettierrc`. Linting is enforced by ESLint (`frontend/eslint.config.js`, run in CI with `npm run lint`). The rules below reflect that config.

- **Indentation:** 2 spaces. No tabs.
- **Semicolons:** Always use semicolons at the end of statements.
- **Quotes:** Single quotes for TypeScript strings. Double quotes for JSX attributes.
- **Line length:** Keep lines under 100 characters.
- **Variable declarations:** Use `const` by default. Use `let` only when reassignment is required. Never use `var`.
- **Trailing commas:** Add trailing commas in multiline arrays and objects.
- **Braces:** Always use curly braces for `if`, `else`, `for`, and `while` blocks, even for single-line bodies.
- **Imports:** Use the `@/` alias for imports from `src/`. Import order is enforced by `eslint-plugin-simple-import-sort` in these groups, separated by a blank line: `react` and external packages, then `@/components`, `@/context`, `@/hooks`, `@/api`, `@/types`, `@/constants`, `@/lib`, and finally relative imports. Run `npm run lint -- --fix` to sort automatically.

### Backend (Python)

Formatting and linting are enforced by Ruff: it runs on save through the workspace editor settings, and CI checks it with `ruff check .` and `ruff format --check .`. Configuration lives in `backend/pyproject.toml` (`line-length = 100`; lint rules `E` pycodestyle, `F` pyflakes and `I` import sorting). The rules below reflect that config.

- **Indentation:** 4 spaces. No tabs.
- **Quotes:** Double quotes for strings, the Ruff formatter default. Use single quotes only when the string itself contains double quotes.
- **Line length:** Keep lines under 100 characters.
- **Imports:** Group in this order, separated by a blank line: standard library first, third-party packages second, local imports third. Ruff's `I` rule enforces this ordering; run `ruff check --fix .` to sort automatically.
- **Type hints:** Always annotate function parameters and return types.
- **F-strings:** Use f-strings for string formatting. Avoid `.format()` and `%` formatting.

---

## 3. Comments and Documentation

- Comments should explain **why** the code exists, not what it is doing. The code itself should explain what.
- Use single-line comments (`//` in TypeScript, `#` in Python) for brief inline explanations, placed on the line above the code they describe.
- Use JSDoc (`/** ... */`) in TypeScript and docstrings (`""" ... """`) in Python to document the purpose, parameters, and return types of complex functions.
- Mark incomplete work with `// TODO: explanation` or `# TODO: explanation`.

---

## 4. Frontend (React and TypeScript)

- **Component types:** Only functional components. Class components are not permitted.
- **Props and state:** Always define explicit `interface` or `type` objects for component props and state. Never use `any`. Use `unknown` with type narrowing if the type is genuinely unclear.
- **Destructuring:** Always destructure props directly in the function signature.

```tsx
function MatchCard({ homeTeam, awayTeam, kickoffTime }: MatchCardProps) {
```

- **Tailwind className ordering:** Group structural classes first (layout, flex, grid), then visual styling (colors, typography, borders).
- **Async data fetching:** Keep data fetching out of component bodies. Each resource has an API function in `src/api/` (built on `apiGet` in `src/api/client.ts`, with runtime type guards for the response) and a feature hook in `src/hooks/` that wraps the shared `useApiQuery` hook. Query keys and stale times are defined centrally in `src/constants/queries.ts`; every value that shapes a request belongs in its query key.

---

## 5. Backend (Python and FastAPI)

- **Sync route handlers:** Route handlers are plain `def` functions. The database layer (SQLAlchemy `Session` with psycopg2) and the API-Football client (`requests`) are synchronous, and FastAPI runs `def` handlers in a thread pool so they do not block the event loop. Use `async def` only for code that awaits, such as middleware.
- **Error handling:** Route handlers do not use try/except. Services raise `AppError` subclasses from `app/schemas/errors.py` (`NotFoundError`, `UnauthorizedError`, ...), and the central `app_error_handler` registered in `app/main.py` converts them into the standard `{"error": {"status", "code", "message"}}` response. Add a new `AppError` subclass rather than raising `HTTPException` directly. Unhandled exceptions are reported to Sentry when `SENTRY_DSN` is set.
- **Rate limiting:** Decorate each route with `@limiter.limit(...)` below the route decorator. slowapi needs the `request: Request` parameter in the handler signature.

```python
@router.get("/{tournament_id}/matches", response_model=list[MatchResponse])
@limiter.limit("60/minute")
def get_matches(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    tournament_id: Annotated[int, Path(gt=0)],
):
    return matches_service.get_matches(db, tournament_id)
```

- **Dependency injection:** Use FastAPI's `Depends()` with `Annotated` for database sessions and shared dependencies (for example `db: Annotated[Session, Depends(get_db)]`). Never instantiate dependencies inside route handlers directly.
- **Layer separation:** Routes call services. Services call repositories. Repositories handle all database queries. No database logic in route handlers. Services are imported as modules (for example `from app.api.v1.services import matches as matches_service`).
- **Environment variables:** All secrets and configuration values must be read from environment variables via a settings module. Nothing sensitive is hardcoded or committed to the repository.
