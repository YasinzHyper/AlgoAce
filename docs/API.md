# REST API Reference

Base URL: `http://localhost:8000` · All routes (except where noted) require `Authorization: Bearer <supabase_access_token>`.

The interactive Swagger UI at `/docs` is generated from the FastAPI app and is always authoritative for exact request/response shapes; this file explains **purpose and behaviour**.

---

## `/api/user` — `routers/user_router.py`

| Method & Path | Purpose |
|---|---|
| `GET /api/user/` | Return the caller's `public.users` profile row, every column. |
| `POST /api/user/update` | Update the caller's profile row with the fields that are not null; it does not create the row. Body: `UserData` (`models/schema.py`) `{deadline, goal?, weekly_hours?, current_knowledge?}`. |

---

## `/api/roadmap` — `routers/roadmap_router.py`

| Method & Path | Purpose |
|---|---|
| `GET /api/roadmap/` | List all roadmaps owned by the caller: `{roadmaps: [...]}`. `GET /api/roadmap`, which the client calls, is served by the same handler without a redirect and is left out of the OpenAPI schema. |
| `GET /api/roadmap/{roadmap_id}` | Fetch one roadmap (404 if not owned). |
| `POST /api/roadmap/generate` | Body: `UserInput` `{goal, deadline?, weekly_hours?, current_knowledge?, weeks?}`. Runs `RoadmapTool` (Gemini) → runs `ProblemRecommendationTool` to choose each week's problems → inserts the `roadmaps` row, one `tasks` row per week and matching `progress` rows. Nothing is saved when choosing the problems fails or no week gets one; when saving the tasks or progress rows fails, the new roadmap and its rows are deleted again. Returns the model's parsed reply, `{company?, roadmap_data}`, not the saved row: it has no `id`, `user_id` or `created_at`. |
| `DELETE /api/roadmap/{roadmap_id}` | Delete the caller's `roadmaps` row. The handler deletes no `tasks` or `progress` rows itself. |

---

## `/api/problems` — `routers/problem_router.py`

| Method & Path | Purpose |
|---|---|
| `GET /api/problems/catalog` | Search the problem dataset the API holds in memory (`api/dataset/leetcode-problems.csv`); reads no table. Query: `q` (part of the title, at most 100 characters; with `include_description=true`, part of the description as well), `difficulty` (`easy`, `medium` or `hard`), `topic` and `company` (equal to one of the problem's, at most 60 characters each), `ids` (repeat it, at most 100: only those problems, in that order, once each), `limit` (default 20, 1 to 100) and `offset` (default 0). Case is ignored. Returns `{problems, total, limit, offset}`, where `total` counts every match; problems come in id order unless `ids` gives one, each as `{id, title, difficulty, acceptance_rate, related_topics, companies, is_premium, url}`, with the topics and companies as lists. |
| `GET /api/problems/catalog/{problem_id}` | One problem with every field of the dataset: `{problem}`, the fields of a search result plus `description`, `frequency`, `likes`, `dislikes`, `rating`, `discuss_count`, `accepted`, `submissions`, `asked_by_faang`, `solution_link` and `similar_questions`. A field the dataset leaves empty is `null`. `404` when the dataset has no such problem. |
| `GET /api/problems/explain?problem_id=` | Looks the problem up in `api/dataset/leetcode-problems.csv` and asks Gemini, through the CrewAI crew in `agents/crew.py`, for a structured explanation: `{explanation: {problem_understanding, approaches, example_walkthrough, edge_cases, tips}}`, each approach with its time and space complexity. `400` when `problem_id` is missing or not a number, `404` when the dataset has no such problem. |
| `POST /api/problems/recommend/{roadmap_id}` | Re-run problem recommendation for one of the caller's roadmaps (replaces its `tasks` + `progress` rows); `404` for another user's roadmap or one that does not exist. |
| `GET /api/problems/{roadmap_id}` | All `tasks` rows of one of the caller's roadmaps, as stored: `{tasks: [...]}`, each with its `lc_problem_ids` (the ids are not expanded into problems). |
| `GET /api/problems/{roadmap_id}/week/{week}` | The task of one week: `{task: {...}}`, `404` when the roadmap has no task for that week. |
| `PUT /api/problems/{roadmap_id}/week/{week}` | Replace the problem ids and other topics of one week's task. Body: `{lc_problem_ids, other_topics?}`. Returns `{task}`. |
| `DELETE /api/problems/{roadmap_id}` | Delete all tasks for a roadmap. |
| `DELETE /api/problems/{roadmap_id}/week/{week}` | Delete one week's task. |

---

## `/api/progress` — `routers/progress_router.py`

| Method & Path | Purpose |
|---|---|
| `GET /api/progress/task/{task_id}` | Progress row for one week (completed map, %, cached feedback). |
| `GET /api/progress/roadmap/{roadmap_id}` | All progress rows for a roadmap: `{progress_entries: [...]}`. |
| `PUT /api/progress/task/{task_id}/complete` | Body: `CompleteItem` `{type, id, completed}`, where `type` is `problem` or `topic` and `id` the problem id or topic name. Sets that item's completed flag to `completed`, mirrors the change into `problem_completions` / `topic_completions`, recomputes %, and calls `refresh_user_streak()`. Returns `{message, progress}`. |
| `POST /api/progress/task/{task_id}/feedback` | **Week-level AI feedback.** Builds a goal-aware prompt (week N of M, named solved vs pending problems with difficulty + tags) → Gemini JSON → persists `positive_feedback` / `negative_feedback` on the progress row. Returns `{message, progress, focus_areas}`. |
| `GET /api/progress/roadmap/{roadmap_id}/feedback` | Latest cached **roadmap-level** feedback row, or `{feedback: null}`. |
| `POST /api/progress/roadmap/{roadmap_id}/feedback` | **Roadmap-level "AI Coach".** Uses `_compute_roadmap_progress()` so the model sees the exact numbers the UI renders, folds in the user's latest completed interview score, asks Gemini for `{summary, positive, negative, focus_areas:[{topic,reason,action}]}`, persists to `roadmap_feedback` (skipped + logged if the table is missing). Returns `{message, feedback, snapshot: {overall, pace}}`. Answers `429` when the roadmap's latest saved feedback is less than five minutes old. |

---

## `/api/analytics` — `routers/analytics_router.py`

| Method & Path | Purpose |
|---|---|
| `GET /api/analytics/summary` | Everything the `/analytics` page needs: `totals` (problems solved, solved this week, topics completed, current/longest streak), `difficulty_distribution`, `topic_mastery` (from the LeetCode tag join), `weekly_progress`, `daily_activity` (the heatmap) and `recent_activity`. |
| `GET /api/analytics/dashboard` | Payload for the `/dashboard` page: `summary` (the same as `/summary`), `roadmap` (the `/roadmap/{roadmap_id}` snapshot, with `last_feedback`, of the roadmap with the nearest upcoming deadline, or else the most recently created one; `null` without roadmaps), `roadmap_count`, and `next_task` (`{roadmap_id, task_id, week, completed, total}` for that roadmap's first unfinished week, or `null`). It carries no challenge or interview figures: the page reads those from `/api/challenges/stats`, `/api/interviews/stats` and the leaderboard. |
| `GET /api/analytics/roadmaps` | Lightweight progress snapshot for *every* roadmap (used to show inline % on roadmap cards): `{roadmaps: {<roadmap_id>: {roadmap_id, overall, pace, total_weeks, weak_topics}}}`. |
| `GET /api/analytics/roadmap/{roadmap_id}` | Full per-roadmap snapshot via `_compute_roadmap_progress()`: per-week completion, overall %, **pace vs plan** (`expected_percentage`, `delta`, `status`, `days_remaining`), strong/weak topics, difficulty breakdown, plus the most recent `roadmap_feedback` row as `last_feedback`. |

---

## `/api/challenges` — `routers/challenge_router.py`

| Method & Path | Purpose |
|---|---|
| `GET /api/challenges?limit=` | List the caller's challenges (all statuses), newest first: `{challenges: [...]}`. `limit` defaults to 20 and is held between 1 and 100. Lazily finalises `active` rows whose time is up: one with at least one solved problem is scored and marked `completed`, one with none is marked `abandoned`. `GET /api/challenges/stats` and `GET /api/challenges/{challenge_id}` do the same. |
| `GET /api/challenges/recommended?roadmap_id=` | Suggest a challenge config (focus topics, difficulty, duration) derived from the weak topics of the roadmap given by `roadmap_id`, or of the caller's most recent roadmap without it. Does **not** create anything. |
| `GET /api/challenges/stats` | `{completed, active, abandoned, best_score, total_points, avg_accuracy, active_challenge}` — `active_challenge` is fully hydrated so the practice hub can render a Resume card without a second round-trip. |
| `POST /api/challenges/generate` | Body: `GenerateChallengeRequest` `{roadmap_id?, focus_topics?, difficulty?, problem_count?, duration_minutes?}`: `difficulty` is `easy`, `medium`, `hard` or `mixed` (the default), `problem_count` defaults to 4 and is held between 1 and 10, `duration_minutes` defaults to 30 and is held between 5 and 180. Selects matching problems from the dataset (excluding already-solved), inserts a `challenges` row with `status='active'`, returns it hydrated. |
| `GET /api/challenges/{challenge_id}` | One challenge, problems hydrated, plus derived `expires_at_epoch`: `{challenge}`. |
| `PUT /api/challenges/{challenge_id}/solve` | Body: `{problem_id, solved?}` (`solved` defaults to true). Adds the problem to `solved_problem_ids`, or removes it when `solved` is false, while the challenge is active. Returns `{challenge}`. |
| `POST /api/challenges/{challenge_id}/complete` | Body: `{abandoned?: bool}`. Finalises: computes difficulty-weighted score (Easy×10 / Medium×25 / Hard×50) with up to +50% time bonus, sets `status`, mirrors solved problems into `problem_completions` with `source='challenge'`, refreshes streak. Idempotent. |
| `GET /api/challenges/leaderboard/?period=&limit=` | Calls the `get_leaderboard` Postgres function for the period, asking for up to 500 rows. `period` ∈ `week\|month\|all` (the default is `week`, and any other value is read as `week`); `limit` defaults to 10 and is held between 1 and 50. Returns `{period, entries, me}`: the top `limit` ranked entries, with the caller's own entry appended when it is outside them, and the caller's entry as `me` (`null` when the function's rows do not include it). |

---

## `/api/interviews` — `routers/interview_router.py`

| Method & Path | Purpose |
|---|---|
| `GET /api/interviews?limit=` | List the caller's sessions, newest first: `{interviews: [...]}`. `limit` defaults to 20 and is held between 1 and 100. Lazily marks an `active` session `abandoned` once ten minutes have passed after its time was up; `GET /api/interviews/stats` and `GET /api/interviews/{session_id}` do the same. |
| `GET /api/interviews/stats` | `{completed, active, best_score, avg_score, last, active_session}` for dashboard / practice hub. |
| `POST /api/interviews/start` | Body: `StartInterviewRequest` `{roadmap_id?, interview_type?, difficulty?, duration_minutes?, voice_model?}` (defaults: `technical`, `intermediate`, 30 minutes, and `native` unless `INTERVIEW_LIVE_MODEL_DEFAULT` names another). Builds a context snapshot (goal, company, pace, days-remaining, strong/weak topics, recent solves as exclusion list), picks warm-up + main problems for technical interviews, persists the row with the full system prompt baked into `context_snapshot`. |
| `POST /api/interviews/{session_id}/token` | Body: `TokenRequest` `{voice_model?}`; without a known `voice_model` the one chosen at start is used. Mints a **single-use ephemeral Gemini Live token** (`v1alpha auth_tokens.create`) with model, system instruction, voice, input/output transcription, the `end_interview` tool, and context-window compression all locked server-side. Two voice models selectable (`native` / `fast`, env-overridable). The browser never sees `GEMINI_API_KEY`. |
| `GET /api/interviews/{session_id}` | Hydrated session (problems + `expires_at_epoch`): `{session}`. |
| `POST /api/interviews/{session_id}/event` | Body: `{turns: [{role, text, at_ms}]}`. Append finalised transcript turns. Called by the client on every committed turn so the DB transcript survives socket drops. |
| `POST /api/interviews/{session_id}/complete` | Body: `CompleteInterviewRequest` `{abandoned?, notes?}`, where `notes` is the candidate's scratchpad, which goes to the grader with the transcript. Grades the stored transcript with non-live Gemini against the per-type rubric (technical: problem_solving 35% / coding 25% / communication 20% / complexity 10% / independence 10%), persists `rubric_scores`, `overall_score` (0–100), and `feedback {summary, strengths, improvements, focus_areas}`. Mirrors asked problems into `problem_completions` with `source='interview'` when problem_solving ≥ 3/5. Refreshes streak. Sessions with <2 turns finalise as `abandoned`. Idempotent. |

---

## Health — `routers/health_router.py`

| Method & Path | Purpose |
|---|---|
| `GET /health` | **No auth.** `200 {"status": "ok"}` once the app has started and every router has loaded the LeetCode dataset, otherwise `503 {"status": "error", "reason": "problem dataset not loaded"}`. Makes no database call. |
| `GET /health/db` | **No auth.** Reads at most one `roadmaps.id` through the shared Supabase client and does not return it: `200 {"status": "ok"}`, or `503 {"status": "error", "reason": "database read failed"}` when the read fails. |

---

## Error model

- `400` — a request that does not fit the row it names, or a malformed parameter: a solve on a challenge that is no longer active or for a problem outside it (`PUT /api/challenges/{challenge_id}/solve`), a token or transcript request for an interview that is no longer active (`POST /api/interviews/{session_id}/token`, `POST /api/interviews/{session_id}/event`), a problem or topic the task does not contain or an unknown `type` (`PUT /api/progress/task/{task_id}/complete`), and a missing or non-numeric `problem_id` (`GET /api/problems/explain`).
- `401` — a malformed `Authorization` header (not `Bearer <token>`) or a token rejected by Supabase.
- `403` — `GET /api/progress/task/{task_id}`, `PUT /api/progress/task/{task_id}/complete` and `POST /api/progress/task/{task_id}/feedback` answer it for a task in another user's roadmap.
- `404` — row not found **or** not owned by the caller (ownership and existence are not distinguished), apart from the `403` cases above.
- `422` — a request without the `Authorization` header, which the routes declare required, or with a parameter or body that fails validation.
- `429` — `POST /api/progress/roadmap/{roadmap_id}/feedback` when the roadmap's latest saved feedback is less than five minutes old; `detail` is `{message, retry_after_seconds}`.
- `500` — wrapped exception; `detail` contains the message. Gemini failures surface here.
- `503` — `GET /health` and `GET /health/db` as described above, `POST /api/challenges/generate` when no problem can be selected (the dataset is not loaded, or the caller has solved every problem in it) or the challenge cannot be saved, and `POST /api/interviews/start` when the session cannot be saved.

## Checking this document

Every route the app serves should have a row here, and every row a route. From `api/`, with the settings `CONTRIBUTING.md` describes (placeholders are enough), list the app's routes:

```bash
python -c "import main; [print(m.upper(), p) for p, ops in main.app.openapi()['paths'].items() for m in ops]" | grep -E '^(GET|POST|PUT|DELETE) '
```

The `grep` drops the start-up log lines that `import main` prints. Compare the list with the tables: `GET /api/roadmap` is the one route the list leaves out (see above). Query parameters and request bodies are in the same schema, under each operation's `parameters` and `requestBody` and under `components.schemas`, and in the Swagger UI at `/docs`.
