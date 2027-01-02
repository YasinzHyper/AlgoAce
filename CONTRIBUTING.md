# Contributing to AlgoAce

How to run AlgoAce locally, the checks a change has to pass, and the conventions the code follows. For how the pieces fit together, start with [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Running it locally

The API and the client run separately: the API on `http://localhost:8000`, the client on `http://localhost:3000`. CI uses Python 3.13 and Node 24.

**API**, from `api/` (activating the virtual environment is described in [`api/README.md`](api/README.md)):

```bash
python -m venv .venv
pip install -r requirements.txt -r requirements-dev.txt
uvicorn main:app --reload
```

It reads its settings from `api/.env`: copy [`api/.env.example`](api/.env.example), which lists them, and fill in the values. The app does not even import unless `SUPABASE_URL`, `SUPABASE_KEY` and `GEMINI_API_KEY` are all set. `ALLOWED_ORIGINS` (comma-separated) sets the origins CORS allows and defaults to `http://localhost:3000`.

**Client**, from `client/`:

```bash
npm ci
npm run dev
```

It reads `client/.env.local`, which you create from [`client/.env.example`](client/.env.example): `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`, plus `NEXT_PUBLIC_API_URL` (defaults to `http://localhost:8000`) and `NEXT_PUBLIC_SITE_URL` (used for auth email redirects). See [`client/README.md`](client/README.md).

## Checks

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs these on every pull request and every push to `master`, except the last three, which run on pull requests only. Run the ones for the part you changed before you push.

| From | Command | Checks |
|---|---|---|
| `client/` | `npx tsc --noEmit` | types |
| `client/` | `npm run lint` | ESLint (`next lint`) |
| `client/` | `npm run build` | the production build |
| `api/` | `python -c "import main"` | the app imports, with every router |
| `api/` | `python -m pytest -q` | the tests |
| `api/` | `python -m ruff check .` | ruff, with its default rules |
| `client/` | `npm run test:e2e` | the end-to-end suite against a local Supabase (CI job `e2e`; see "End-to-end tests") |
| repository root | `python -m pytest -q scripts/tests` | the migration linter's tests |
| repository root | `python scripts/lint_migrations.py` | the migrations the change adds only add (see "Schema changes") |
| repository root | `supabase start`, then `supabase db reset` | the migrations build a local database (needs Docker and the Supabase CLI; CI also runs `scripts/check_schema.sql`) |

- CI runs the client checks with placeholder values for `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`, and `import main` with placeholder API settings. Neither talks to Supabase or Gemini, so placeholders work locally too.
- `npm run lint` must not report a warning that `master` does not already report (#33 tracks the existing ones).
- The tests need no settings and no network: they set placeholders themselves and replace the Supabase and Gemini clients with in-memory fakes. [`api/README.md`](api/README.md#running-the-tests) describes the fixtures.
- `api/ruff.toml` lists, file by file, the rules a file does not pass yet (#28 tracks fixing them). Remove a rule from a file's entry once its findings are fixed, and do not add entries: a new file has to pass the whole set. One rule to know there is `BLE001`: an `except Exception` has to re-raise or log with `logger.exception`, so a fallback that only logs a warning names the exceptions it expects.
- The migration linter checks what `HEAD` adds under `supabase/migrations/` since a base commit: `origin/master` when it is given none, so fetch first. CI passes `HEAD^1`, the tip of `master` that the pull request is merged onto. It needs only Python and git; its tests need `pytest` from `api/requirements-dev.txt`.

## End-to-end tests

The Playwright tests in `client/e2e/` drive the app in a browser the way a user does: the client, the API and a database together. `npm run test:e2e`, from `client/`, runs [`client/e2e/run.sh`](client/e2e/run.sh), which:

1. starts a local Supabase with the CLI (`supabase start`, which builds the schema from `supabase/migrations/`), unless one is already running;
2. runs [`client/e2e/seed.mjs`](client/e2e/seed.mjs), which creates the test user through the local auth admin API and gives it one roadmap with a task and a progress row per week, from [`client/e2e/seed-data.json`](client/e2e/seed-data.json), plus a completion row for each problem it has solved (the analytics count those), its streak and a profile row in `public.users`. It also creates a second user with no data, for the challenge test, whose solves would otherwise change the first user's counts. It deletes and recreates both users each time, and refuses a Supabase that is not on `localhost` or `127.0.0.1`;
3. builds the client (`npm run build`) against the local Supabase and an API on `http://127.0.0.1:8000`;
4. runs `npx playwright test`. [`client/playwright.config.ts`](client/playwright.config.ts) starts the API (with the local stack's service-role key, since row-level security leaves the anon key nothing to read) and `next start` on `http://localhost:3000`, and stops both at the end.

- It needs Docker, the Supabase CLI, the API's Python dependencies and a Playwright browser (`npx playwright install chromium`). The API is started with `python`; set `E2E_PYTHON` to use another interpreter, for example `.venv/bin/python`, relative to `api/`. After a change to the migrations, run `supabase db reset` before the suite.
- Arguments go to Playwright: `npm run test:e2e -- --headed`, `npm run test:e2e -- e2e/smoke.spec.ts`. The report is written to `client/playwright-report/` (`npx playwright show-report`) and failure screenshots and traces to `client/test-results/`. CI uploads both as the `playwright-report` artifact.
- The suite calls no external service. The page may reach `localhost` and `127.0.0.1` only (`client/e2e/fixtures.ts` aborts every other request), the API gets a placeholder Gemini key, and no test walks a flow that calls a model.
- The test users' emails and passwords in `seed-data.json` are throwaway values for the local database; they exist nowhere else.
- Tests import `test` and `expect` from `client/e2e/fixtures.ts`, and find elements by role, label and visible text, so the application code needs no test ids. `signIn(page)` signs the test user in (`signIn(page, challengeUser)` the challenge test's user), and `attachScreenshots(page, testInfo, name)` adds full-page screenshots of the page at desktop width and at phone width (390 px) to the report.
- The suite walks signing in, the dashboard's roadmap card, the roadmap list, a roadmap's page and one of its weeks, the problems list and a problem page, marking a problem complete (and unmarking it again, so tests do not depend on their order), the analytics page, and a timed challenge from the challenges page through solving a problem to its result and its place among the past challenges. It opens a problem page's explanation panel too, answering the page's explanation request itself (`page.route`) so that no model is called, and checks that the request carries the session's token, that the panel shows the reply's headings, list items and paragraphs with its text as written (angle brackets included), and that the API refuses an explanation request without a valid one. It searches and filters a week of the problems list, which asks the problem catalog (`GET /api/problems/catalog`) for the week's problems, and shows the list's loading, error and empty-week states by holding back, failing or changing the API's answers (`page.route`). It opens a problem page by its address, which asks the catalog for that one problem (`GET /api/problems/catalog/{problem_id}`), and shows the page's loading, error and not-found states the same way. It also calls the catalog routes directly, with the token the signed-in client sends. As the second user, it asks the recommendation route (`POST /api/problems/recommend/{roadmap_id}`) for the test user's roadmap and for one that does not exist, and checks that both are answered 404 and the test user's tasks are unchanged; it never sends that route the test user's own roadmap, whose tasks the route would replace. It calls the profile routes (`GET /api/user/`, `POST /api/user/update`) with the signed-in user's token and checks that they take it from the `Authorization` header only: the same token in the query string is answered 422 and a rejected one 401, and the profile row is left as it was.

## Backend conventions (`api/`)

- **One router per area.** Each module in `api/routers/` serves one area and is mounted in `api/main.py`, under `/api/<area>` for all but the health routes (`app.include_router(..., prefix="/api/<area>")`). A new endpoint goes in the router for its area; a new area gets its own router.
- **Routes require a signed-in caller.** A route takes `user=Depends(get_current_user)`: the dependency checks the `Authorization: Bearer <token>` header with Supabase Auth and answers 401 when the header is malformed or the token is invalid. A request with no `Authorization` header is answered 422 for now, because the header is declared required (`Header(...)`). Routers define their own copy of `get_current_user` for now; #30 tracks a single shared one, which also answers 401 for a missing header.
- **An ownership filter on every query.** Every `select`, `update` and `delete` on a table that holds users' rows carries `.eq("user_id", user_id)`, with the id from `get_current_user`; every `insert` sets `user_id` from it, never from the request body. A route that looks a row up by id filters by the user as well and answers 404 when nothing comes back. The API reaches the database with a key that row-level security does not restrict, so these filters are what keep users' data apart.
- **`HTTPException` passes through.** A handler that catches exceptions re-raises `HTTPException` before its generic `except`, so a 401, 404 or 422 does not become a 500 (#23 tracks the handlers that do not yet):

  ```python
  try:
      ...
  except HTTPException:
      raise
  except Exception as e:
      raise HTTPException(status_code=500, detail=...) from e
  ```

- **Request bodies are pydantic models**, with bounds on what they accept (`Field(ge=1, le=52)`, `max_length=...`). They are defined in the router that uses them, or in `api/models/schema.py` when several routers share them.
- **Where shared code goes.** `api/supabase_client.py` holds the one Supabase client: import it, do not create another. Gemini-backed tools are in `api/tools.py` (#31 tracks moving every Gemini call into one module). Logic that more than one router needs goes in `api/services/`, rather than being imported from another router.
- **Log, do not print.** A module logs through `logger = logging.getLogger(__name__)`. A condition the code expects and handles (a missing optional table, a fallback) logs at `info` or `warning`; a failure logs at `error` with the exception (`logger.exception(...)` inside the `except`, which adds the traceback). Never log a whole model reply, a request body or a user's data: log its size or a short prefix. `api/config.py` sets the level from `LOG_LEVEL` (default `INFO`); a new top-level module or package goes into its `APP_LOGGERS`. Some modules still `print()`; #25 tracks them.
- **Tests come with the change.** Backend changes add pytest tests in `api/tests/` that execute the changed lines, using the fixtures from `api/tests/conftest.py` (`client`, `supabase_fake`, `gemini_fake`, `auth_header`). For a route that reads or writes a user's rows, test that another user's rows are neither returned nor changed.

## Frontend conventions (`client/`)

- **Data goes through hooks.** Backend calls live in `client/src/hooks/`, one file per area (`use-challenges.ts`, `use-dashboard.ts`, ...). A hook returns `{ data, loading, error, refresh, ...actions }`, and pages and components call hooks rather than `fetch`. Some older pages still call `fetch` themselves; new code does not.
- **One API helper.** Hooks build URLs from `API_BASE` in `client/src/utils/api.ts` (`NEXT_PUBLIC_API_URL`, or `http://localhost:8000`) and send the Supabase session's access token as `Authorization: Bearer <token>`. `authedFetch` in `use-challenges.ts` shows the pattern. `client/src/lib/api.ts` is an unused duplicate (#32).
- **Components.** Build on the shadcn/ui components in `client/src/components/ui` and the layout in `client/src/components/layout` and `client/src/components/sidebar`. No new UI library.
- **Loading, empty and error states.** Every view that loads data shows all three, and works at phone width.
- **Auth.** `client/src/middleware.ts` sends signed-out visitors to `/login` from every page except `/login`, `/signup` and `/auth/callback`, and signed-in visitors from `/login` and `/signup` to the home page; `client/e2e/page-gate.spec.ts` checks both. The browser uses Supabase for sign-in and the session only. It never queries a table: all data goes through the API.

## Schema changes

The schema is defined by the migration files in `supabase/migrations/`, starting from a baseline that reproduces production. [`docs/DATABASE.md`](docs/DATABASE.md) describes the layout and the tables; [`api/schema.md`](api/schema.md) is the older record.

- Changes only add: new tables, columns, indexes and functions, safe to run twice (`CREATE TABLE IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`). A new column is nullable or has a default. Dropping, renaming or changing something that exists needs the owner's decision: open an issue first.
- A new table enables row-level security (`ALTER TABLE public.<name> ENABLE ROW LEVEL SECURITY;`). Every table in production has it on, and so does the baseline.
- Code that reads a newer table or column catches a failed read and degrades (to `null` or an empty list) instead of answering 500, so the API still works against a database the change has not reached yet.
- In the pull request, add the change as a new file under `supabase/migrations/` (`supabase migration new <name>`), update `docs/DATABASE.md`, and say that the change needs the SQL applied. Applying it to the production database is a separate step from merging.
- Files added under `supabase/migrations/` are checked by `scripts/lint_migrations.py`, which passes only changes that add; the baseline is exempt, and is never applied to production.

## Branches, commits and pull requests

- Branch from `master`, the default branch (`main` is stale). Name the branch after the kind of change and a short slug: `feat/...` (older branches use `feature/...`), `fix/...`, `chore/...` or `docs/...`, for example `chore/ci-workflow` or `docs/agpl-license-readme-intro`. A branch named `test/...` cannot be pushed while the repository has a branch called `test`.
- Commit subjects are imperative and in sentence case, under about 70 characters, with no full stop: "Add health routes to the API", "Fix login issues". A body, when there is one, says why.
- One change per pull request. Leave out unrelated refactors, renames and reformatting. The repository has no formatter configuration, so match the style of the file you are in.
- Title the pull request like a commit subject. The description says what changed and why, how it was verified (the commands you ran and their results, and what you could not check) and what could go wrong, and links the issue with `Fixes #<n>`.
- Pull requests are squash-merged, so the title becomes the commit subject on `master`, with the pull request number added: "Add health routes to the API (#52)".
- Every commit on `master` is deployed: the client by Vercel, the API by Railway. Keep `master` deployable, and update the matching doc in `docs/` when you change behaviour.
