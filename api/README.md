# AlgoAce API

FastAPI backend for AlgoAce. Exposes REST endpoints for roadmap generation, problem recommendation, progress tracking, analytics, timed challenges, and the voice-based AI mock interviewer. All persistence goes through Supabase; all AI calls go through Google Gemini.

> See [`../docs/API.md`](../docs/API.md) for the full endpoint reference and [`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) for how the pieces fit together.

## Setup

1. Navigate to the `/api` directory:
```bash
cd api
```

2. Create a virtual environment:
```bash
python3 -m venv .venv
```

3. Activate the virtual environment:
- **Linux / WSL / macOS:**
```bash
source .venv/bin/activate
```
- **Windows (CMD):**
```bash
.venv\Scripts\activate
```
- **Windows (PowerShell):**
```bash
.venv\Scripts\Activate.ps1
```

4. Install dependencies:
```bash
pip install -r requirements.txt
```

5. Create `api/.env` from the example and fill in the values (`copy .env.example .env` in CMD):

```bash
cp .env.example .env
```

[`.env.example`](.env.example) lists the settings the API reads, each with a one-line comment. `SUPABASE_URL`, `SUPABASE_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY` (the same value as `GEMINI_API_KEY`) and `MODEL` are required; the others are optional and commented out with their defaults. `SUPABASE_KEY` is the project's service-role (secret) key, not the anon key: the API cannot read its tables with the anon key. Keep it out of the client and out of git.

One optional setting is not in the example yet: `LOG_LEVEL` (`DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL`; default `INFO`) sets how much the API's own modules log. They write to standard output as `LEVEL module: message`; an unknown value falls back to `INFO` with a warning. Libraries the API uses still log warnings and errors only.

6. Run the development server:
```bash
uvicorn main:app --reload
# or: python start_server.py  (validates env vars first)
```

The API will be available at `http://localhost:8000`

## Running the tests

The tests replace the Supabase and Gemini clients with in-memory fakes (`tests/fakes.py`), so they need no `.env`, no real keys and no network. From `api/`:

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

`tests/conftest.py` sets placeholder settings before the app is imported, swaps every client for a fake before each test, and makes any connection to an address other than this machine fail. Fixtures for new tests: `client` (a FastAPI `TestClient`), `supabase_fake` (seed rows with `seed()`, read them back with `rows()`), `gemini_fake` (queue model replies in `models.responses`) and `auth_header(user_id)` (an `Authorization` header the fake auth accepts). CI runs the same command on every pull request.

The same install brings in [ruff](https://docs.astral.sh/ruff/), which CI runs as well. Its settings are in `ruff.toml`:

```bash
python -m ruff check .
```

---

## Note: Prerequisites for Linux / WSL

If you are on Ubuntu/Debian (including WSL), ensure the following are installed before proceeding:

```bash
# Install Python 3 and required tooling
sudo apt update
sudo apt install -y python3 python3-pip python3.12-venv
```

> **Note:** The `python3-venv` package (or `python3.12-venv` for Python 3.12) is required to create virtual environments on Ubuntu/Debian. Without it, `python3 -m venv` will fail.

---

## API Documentation

Once the server is running, you can access:
- Interactive API docs (Swagger UI): `http://localhost:8000/docs`
- Alternative API docs (ReDoc): `http://localhost:8000/redoc`
- Hand-written reference with payload shapes: [`../docs/API.md`](../docs/API.md)

## Project Structure

```
api/
├── main.py                  # FastAPI app, CORS, router registration
├── config.py                # Loads + validates env vars
├── start_server.py          # Convenience launcher (env check → uvicorn)
├── supabase_client.py       # Shared Supabase client instance
├── tools.py                 # Gemini-backed BaseTool impls
│                            #   (RoadmapTool, ProblemRecommendationTool, …)
│
├── routers/                 # One module per URL prefix (all mounted in main.py)
│   ├── roadmap_router.py    #   /api/roadmap     — list/get/generate/delete
│   ├── problem_router.py    #   /api/problems    — recommend, per-week CRUD,
│   │                        #                      AI explanations
│   ├── progress_router.py   #   /api/progress    — mark complete, week +
│   │                        #                      roadmap-level AI feedback
│   ├── analytics_router.py  #   /api/analytics   — summary, dashboard,
│   │                        #                      per-roadmap pace/topic stats
│   ├── challenge_router.py  #   /api/challenges  — generate/solve/complete,
│   │                        #                      stats, recommended, leaderboard
│   ├── interview_router.py  #   /api/interviews  — start, mint Live token,
│   │                        #                      transcript events, grade
│   └── user_router.py       #   /api/user        — profile read/update
│
├── agents/                  # CrewAI agent layer (multi-agent orchestration)
│   ├── specialized.py       #   RoadmapAgent, ProblemRecommenderAgent, …
│   └── crew.py              #   DSACrew wiring (currently scaffolding —
│                            #   routers call the tools directly today)
│
├── services/
│   ├── problem_dataset.py   # loads the dataset once for every router
│   └── problem_service.py   # generate_and_save_recommendations():
│                            #   runs the recommender tool, writes tasks +
│                            #   bootstraps progress rows for a new roadmap
│
├── models/
│   └── schema.py            # Pydantic request models (UserInput, RoadmapData…)
│
├── scripts/
│   └── backfill_completions.py  # One-off: mirror legacy progress.completed
│                                #   JSON into problem_/topic_completions
│                                #   Run: python -m scripts.backfill_completions
│
├── dataset/
│   └── leetcode-problems.csv    # ~1800 problems: id, title, description,
│                                #   difficulty, related_topics, companies, …
│                                #   Loaded into pandas at import time by the
│                                #   problem/analytics/challenge/interview routers
│
├── tests/                   # pytest suite; fake Supabase + Gemini clients
│                            #   in tests/fakes.py, wiring in conftest.py
│
├── db/                      # Local ChromaDB store (CrewAI CSVSearchTool)
├── schema.md                # Canonical SQL schema + every migration applied
├── requirements.txt
├── requirements-dev.txt     # Test and lint dependencies (pytest, httpx, ruff)
└── ruff.toml                # Linter settings, and what each file still has to fix
```

## How a request works

1. The Next.js client attaches the user's Supabase session JWT as `Authorization: Bearer <token>`.
2. Every router defines a `get_current_user` dependency that calls `supabase.auth.get_user(token)`; an invalid/absent token → `401`.
3. Handlers read/write Supabase tables directly via `supabase.table(...)`, hydrate problem metadata from the in-memory pandas DataFrame, and call Gemini through `google-genai` (text) or mint ephemeral Gemini Live tokens (voice).
4. Anything that records a solve also calls the `refresh_user_streak(user_id)` Postgres function so streak stats stay consistent.

## Database

The source of truth for the Postgres schema is [`schema.md`](schema.md) — it contains the base tables **and** every additive migration (roadmap_feedback, challenges, leaderboard RPC, interview_sessions, …) in the order they should be applied to a fresh Supabase project. See [`../docs/DATABASE.md`](../docs/DATABASE.md) for a narrated table-by-table reference.

## Development notes

- FastAPI + Pydantic v2 for the web layer.
- `pandas` is a hard dependency — `services/problem_dataset.py` loads `dataset/leetcode-problems.csv` once at import time, and the API will not start without it.
- Gemini calls that need structured output use `response_mime_type="application/json"` so responses can be parsed deterministically.
- CrewAI is wired but currently dormant: routers invoke `RoadmapTool` / `ProblemRecommendationTool` directly. The `DSACrew` orchestrator in `agents/crew.py` is scaffolding for the planned multi-agent upgrade.
- CORS is locked to `http://localhost:3000` in `main.py`; widen it for deployed environments.
