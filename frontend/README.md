# Frontend

React + TypeScript frontend for MatchTrack.

Built with Vite, Tailwind CSS, React Router, and Sentry. The frontend communicates only with the FastAPI backend and never calls API-Football directly.

---

## Tech Stack

- React
- TypeScript
- Vite
- Tailwind CSS v4
- React Router
- TanStack Query
- Vitest + Testing Library
- StrykerJS
- Sentry
- Radix UI
- shadcn/ui

---

## Setup

Use Node.js 24. The version is pinned in three places that must stay in step:

- [.nvmrc](.nvmrc), which CI reads
- `engines.node` in [package.json](package.json), which Vercel uses for production builds (it takes precedence over the project setting) and npm checks on install
- the `FROM node:` line in the [Dockerfile](Dockerfile)

When you change `engines`, also update the root `engines` entry in `package-lock.json`.

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

The app runs at:

```txt
http://localhost:5173
```

---

## Environment Variables

Create a `.env` file in `frontend/`:

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
VITE_SENTRY_DSN=
VITE_ENVIRONMENT=development
```

| Variable            | Required | Used in             | Purpose                                                    |
| ------------------- | -------- | ------------------- | ---------------------------------------------------------- |
| `VITE_API_BASE_URL` | Yes      | `src/api/client.ts` | Backend API base URL; the app throws on startup without it |
| `VITE_SENTRY_DSN`   | No       | `src/main.tsx`      | Sentry DSN; leave empty to disable reporting               |
| `VITE_ENVIRONMENT`  | No       | `src/main.tsx`      | Environment tag for Sentry events                          |

Notes:

- All frontend environment variables must start with `VITE_`
- Vite inlines these values at build time, so changing them requires a rebuild (the Docker image receives `VITE_API_BASE_URL` as a build argument)
- These values are exposed to the browser, so never include secrets
- Do not include a trailing `/` for the API base URL

---

## Theme System

The application supports light and dark themes.

- Theme preference is stored in localStorage
- Theme state is managed through ThemeContext
- Styling is driven through CSS variables
- Theme transitions are animated for colors, borders, and shadows

---

## Project Structure

```txt
src/
  api/          raw backend API calls
  assets/       static assets
  components/   reusable UI components
  config/       reserved for frontend config (currently empty)
  constants/    app-wide constants including query keys and cache timings
  context/      React context providers
  hooks/        frontend business logic
  lib/          tailwind cn function
  pages/        route-level page components
  styles/       global styles
  types/        shared TypeScript types
  utils/        helper functions
```

---

## API Communication

- All requests go through the FastAPI backend
- The frontend never calls API-Football directly
- Base URL is configured via `VITE_API_BASE_URL`
- Requests should be defined in `src/api/`
- API hooks in `src/hooks/` wrap TanStack Query and expose UI-friendly loading, error, retry, and refresh state

---

## Frontend Caching

TanStack Query is used for frontend request state, caching, retries, and background refresh behavior.

- API hooks use `useQuery` through a shared `useApiQuery` wrapper
- Query keys are centralized so cached data is scoped by resource and parameters
- Cached data prevents unnecessary loading states when navigating between pages
- Failed requests retry automatically using a controlled retry count and delay
- Manual retry actions remain available through hook return values
- `staleTime` controls when cached data should be considered old
- `gcTime` controls how long inactive cached data remains in memory
- Live match data can refetch on an interval while finished/static data does not poll

Backend caching and frontend caching serve different purposes:

- Backend cache stores server responses in PostgreSQL to avoid rebuilding them from the database on every request (the API-Football quota is protected separately, because only the scheduled refresh jobs call API-Football)
- Frontend cache improves navigation speed and avoids redundant backend requests

---

## Observability

Sentry is integrated for error tracking and session replay.

- Unhandled errors are captured automatically via `ErrorBoundary`
- Failed API calls are shown to users through `ErrorState` and are not currently reported to Sentry; use `Sentry.captureException` where an error should be reported explicitly
- Performance tracing samples 20% of transactions
- Session replay is enabled for error events (100%) and 5% of sessions otherwise
- `VITE_ENVIRONMENT` tags errors by environment in the Sentry dashboard
- `VITE_SENTRY_DSN` is intentionally public — protection is handled via allowed domains in Sentry project settings

---

## Styling

- Tailwind CSS is used for styling
- Global styles and variables are defined in `src/styles/`
- Prefer utility classes over custom CSS
- Use CSS variables for theme consistency

---

## Testing

Vitest is used for frontend unit and integration-style tests. StrykerJS is used for mutation testing to validate test quality.

Run the full frontend test suite once:

```bash
npm run test:run
```

Run tests in watch mode during development:

```bash
npm run test
```

Run unit-focused tests for hooks, utilities, context, API helpers, and isolated components:

```bash
npm run test:run -- src/hooks src/utils src/lib src/context src/api src/components
```

Run integration-style tests for routed pages and component interactions:

```bash
npm run test:run -- src/pages src/components
```

Run coverage:

```bash
npm run test:coverage
```

Run mutation testing:

```bash
npm run test:mutation
```

Stryker writes its HTML report to `reports/mutation/index.html` (gitignored). The analysed results are recorded in: [Mutation Testing Reports](/frontend/reports/mutation-testing.md).

Local focused mutation runs may use `stryker.local.config.mjs`, which should remain untracked.

---

## Error Handling

The frontend distinguishes between:

- Loading states
- Empty states
- Recoverable API failures
- Non-recoverable failures

User-facing feedback is provided through reusable ErrorState and EmptyState components. Automatic retries are handled through TanStack Query. Components should use full error states only when no cached data is available; stale cached data may remain visible while a background refresh fails.

---

## Formatting

Prettier is used for consistent formatting.

Format all files:

```bash
npm run format
```

Check formatting:

```bash
npm run format:check
```

Formatting rules are defined in:

```txt
.prettierrc
```

The repository's [.gitattributes](../.gitattributes) checks text files out with LF line endings on every platform, which Prettier expects. A Windows checkout made before `.gitattributes` was added keeps its CRLF files, and `format:check` reports them, until they are checked out again. With no uncommitted changes (check `git status` first), run this from the repository root in Git Bash. It deletes the tracked files and checks them out again:

```bash
git ls-files -z | xargs -0 rm -f
git checkout -- .
```

---

## Development Guidelines

- Use functional components only
- Define explicit types/interfaces for props
- Avoid `any`; use `unknown` if necessary
- Keep components focused and reusable
- Keep data fetching out of components (use hooks/services)
- Always destructure props in function signatures
- Use TanStack Query hooks for API-backed data
- Include all request-shaping values in query keys, such as IDs, filters, groups, and search terms
- Use `isLoading` for first-load skeletons and `isRefreshing` only for background update indicators
- Use `const` by default; avoid `let` unless necessary

---

## Notes

- Do not store secrets in frontend code
- All sensitive logic must remain in the backend
- Keep this README focused on frontend-specific concerns
