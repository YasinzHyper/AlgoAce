"""What the interview router logs.

Each fallback of the mock-interview routes logs one line through the
module's logger and still answers as before; the healthy paths log nothing.
"""

import json
import logging
from datetime import UTC, datetime

USER_A = "00000000-0000-4000-8000-00000000000a"
USER_B = "00000000-0000-4000-8000-00000000000b"
LOGGER = "routers.interview_router"

# Problem 1 in dataset/leetcode-problems.csv is Two Sum (Easy), problem 2 Add Two Numbers (Medium).
EASY = 1
MEDIUM = 2

TABLE_ERROR = RuntimeError('relation "public.interview_sessions" does not exist')
UPDATE_ERROR = RuntimeError("canceling statement due to statement timeout")
STREAK_ERROR = RuntimeError("function public.refresh_user_streak(uuid) does not exist")

# Long past, so a 30-minute session started then is stale.
EXPIRED_START = "2026-11-01T10:00:00+00:00"

TRANSCRIPT = [
    {"role": "model", "text": "Walk me through your approach.", "at_ms": 0},
    {"role": "user", "text": "I would use a hash map.", "at_ms": 1000},
]

# A reply that scores 4 of 5 on every technical dimension: 80 overall, enough to mirror the problems.
SCORING_REPLY = json.dumps(
    {
        "rubric_scores": {
            "problem_solving": 4,
            "coding": 4,
            "communication": 4,
            "complexity_analysis": 4,
            "independence": 4,
        },
        "feedback": {"summary": "Solid.", "strengths": [], "improvements": [], "focus_areas": []},
    }
)


def seed_session(supabase_fake, owner, *, status="active", started_at=None, transcript=(), overall_score=None):
    """A 30-minute technical session of `owner` on an Easy and a Medium problem."""
    started_at = started_at or datetime.now(UTC).isoformat()
    [row] = supabase_fake.seed(
        "interview_sessions",
        [
            {
                "user_id": owner,
                "roadmap_id": None,
                "interview_type": "technical",
                "difficulty": "intermediate",
                "duration_minutes": 30,
                "status": status,
                "context_snapshot": {
                    "problems": [{"id": EASY, "role": "warmup"}, {"id": MEDIUM, "role": "main"}],
                },
                "problem_ids": [EASY, MEDIUM],
                "transcript": list(transcript),
                "overall_score": overall_score,
                "started_at": started_at,
                "completed_at": None,
                "created_at": started_at,
            }
        ],
    )
    return row


def make_table_fail(monkeypatch, supabase_fake, table_name, error):
    """Make every query on `table_name` raise `error`; other tables work as before."""
    real_table = supabase_fake.table

    def table(name):
        query = real_table(name)
        if name == table_name:

            def execute():
                raise error

            query.execute = execute
        return query

    monkeypatch.setattr(supabase_fake, "table", table)


def make_updates_fail(monkeypatch, supabase_fake, table_name, error):
    """Make updates of `table_name` raise `error`; its reads and other tables work as before."""
    real_table = supabase_fake.table

    def table(name):
        query = real_table(name)
        if name == table_name:
            real_update = query.update

            def update(values):
                real_update(values)

                def execute():
                    raise error

                query.execute = execute
                return query

            query.update = update
        return query

    monkeypatch.setattr(supabase_fake, "table", table)


def fail_rpc(supabase_fake, name, error):
    def handler(params):
        raise error

    supabase_fake.rpc_handlers[name] = handler


def records(caplog):
    return [r for r in caplog.records if r.name == LOGGER]


# --- GET /api/interviews


def test_list_returns_the_callers_interviews_and_logs_nothing(client, supabase_fake, auth_header, caplog):
    mine = seed_session(supabase_fake, USER_A)
    seed_session(supabase_fake, USER_B)

    response = client.get("/api/interviews", headers=auth_header(USER_A))

    assert response.status_code == 200
    interviews = response.json()["interviews"]
    assert [i["id"] for i in interviews] == [mine["id"]]
    assert interviews[0]["status"] == "active"
    assert records(caplog) == []


def test_list_answers_no_interviews_and_logs_a_warning_when_the_table_cannot_be_read(
    client, supabase_fake, auth_header, monkeypatch, caplog
):
    seed_session(supabase_fake, USER_A)
    make_table_fail(monkeypatch, supabase_fake, "interview_sessions", TABLE_ERROR)

    response = client.get("/api/interviews", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"interviews": []}
    [record] = records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == (
        'Interviews: list skipped (table missing?): relation "public.interview_sessions" does not exist'
    )
    assert record.exc_info is None


# --- GET /api/interviews/stats


def test_stats_count_the_callers_interviews_and_log_nothing(client, supabase_fake, auth_header, caplog):
    active = seed_session(supabase_fake, USER_A)
    completed = seed_session(supabase_fake, USER_A, status="completed", overall_score=70)
    seed_session(supabase_fake, USER_B, status="completed", overall_score=90)
    seed_session(supabase_fake, USER_B)

    response = client.get("/api/interviews/stats", headers=auth_header(USER_A))

    assert response.status_code == 200
    body = response.json()
    assert body["completed"] == 1
    assert body["active"] == 1
    assert body["best_score"] == 70
    assert body["avg_score"] == 70
    assert body["last"]["id"] == completed["id"]
    assert body["active_session"]["id"] == active["id"]
    assert records(caplog) == []


def test_stats_answer_zeros_and_log_a_warning_when_the_table_cannot_be_read(
    client, supabase_fake, auth_header, monkeypatch, caplog
):
    seed_session(supabase_fake, USER_A)
    make_table_fail(monkeypatch, supabase_fake, "interview_sessions", TABLE_ERROR)

    response = client.get("/api/interviews/stats", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"completed": 0, "active": 0, "best_score": None, "avg_score": None, "last": None}
    [record] = records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == 'Interviews: stats skipped: relation "public.interview_sessions" does not exist'
    assert record.exc_info is None


# --- Lazy finalising of a session that has gone stale


def test_a_stale_session_is_marked_abandoned_without_logging(client, supabase_fake, auth_header, caplog):
    row = seed_session(supabase_fake, USER_A, started_at=EXPIRED_START)

    response = client.get(f"/api/interviews/{row['id']}", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json()["session"]["status"] == "abandoned"
    [stored] = supabase_fake.rows("interview_sessions")
    assert stored["status"] == "abandoned"
    assert stored["completed_at"] is not None
    assert records(caplog) == []


def test_a_failed_lazy_finalise_keeps_the_row_and_logs_a_warning(
    client, supabase_fake, auth_header, monkeypatch, caplog
):
    row = seed_session(supabase_fake, USER_A, started_at=EXPIRED_START)
    make_updates_fail(monkeypatch, supabase_fake, "interview_sessions", UPDATE_ERROR)

    response = client.get("/api/interviews", headers=auth_header(USER_A))

    assert response.status_code == 200
    [interview] = response.json()["interviews"]
    assert interview["id"] == row["id"]
    assert interview["status"] == "active"
    assert supabase_fake.rows("interview_sessions")[0]["status"] == "active"
    [record] = records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == (
        f"Interviews: lazy finalise skipped for {row['id']}: canceling statement due to statement timeout"
    )
    assert record.exc_info is None


# --- POST /api/interviews/start


START_BODY = {"interview_type": "technical", "difficulty": "intermediate", "duration_minutes": 30}


def test_start_stores_the_session_for_the_caller_and_logs_nothing(client, supabase_fake, auth_header, caplog):
    response = client.post("/api/interviews/start", json=START_BODY, headers=auth_header(USER_A))

    assert response.status_code == 200
    session = response.json()["session"]
    assert session["user_id"] == USER_A
    assert session["status"] == "active"
    assert len(session["problem_ids"]) == 2
    [stored] = supabase_fake.rows("interview_sessions")
    assert stored["user_id"] == USER_A
    assert records(caplog) == []


def test_start_answers_503_and_logs_an_error_when_the_insert_fails(
    client, supabase_fake, auth_header, monkeypatch, caplog
):
    make_table_fail(monkeypatch, supabase_fake, "interview_sessions", TABLE_ERROR)

    response = client.post("/api/interviews/start", json=START_BODY, headers=auth_header(USER_A))

    assert response.status_code == 503
    assert response.json() == {
        "detail": "interview_sessions table not available. Apply the latest migration in api/schema.md."
    }
    assert supabase_fake.rows("interview_sessions") == []
    [record] = records(caplog)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "Interviews: insert failed (table missing?)"
    assert record.exc_info[1] is TABLE_ERROR


# --- POST /api/interviews/{id}/complete


def test_complete_scores_the_session_and_mirrors_its_problems_without_logging(
    client, supabase_fake, gemini_fake, auth_header, caplog
):
    row = seed_session(supabase_fake, USER_A, transcript=TRANSCRIPT)
    # Another user's completion of the same problem does not count as the caller's.
    supabase_fake.seed("problem_completions", [{"user_id": USER_B, "problem_id": EASY, "source": "challenge"}])
    gemini_fake.models.responses.append(SCORING_REPLY)

    response = client.post(f"/api/interviews/{row['id']}/complete", json={}, headers=auth_header(USER_A))

    assert response.status_code == 200
    session = response.json()["session"]
    assert session["status"] == "completed"
    assert session["overall_score"] == 80
    mine = [c for c in supabase_fake.rows("problem_completions") if c["user_id"] == USER_A]
    assert sorted((c["problem_id"], c["source"]) for c in mine) == [(EASY, "interview"), (MEDIUM, "interview")]
    assert supabase_fake.rpc_calls == [("refresh_user_streak", {"p_user_id": USER_A})]
    assert records(caplog) == []


def test_a_failed_completion_mirror_keeps_the_result_and_logs_an_error(
    client, supabase_fake, gemini_fake, auth_header, caplog
):
    row = seed_session(supabase_fake, USER_A, transcript=TRANSCRIPT)
    gemini_fake.models.responses.append(SCORING_REPLY)
    fail_rpc(supabase_fake, "refresh_user_streak", STREAK_ERROR)

    response = client.post(f"/api/interviews/{row['id']}/complete", json={}, headers=auth_header(USER_A))

    assert response.status_code == 200
    session = response.json()["session"]
    assert session["status"] == "completed"
    assert session["overall_score"] == 80
    assert supabase_fake.rows("interview_sessions")[0]["status"] == "completed"
    [record] = records(caplog)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "Interviews: completion mirror failed; the interview result was kept"
    assert record.exc_info[1] is STREAK_ERROR
