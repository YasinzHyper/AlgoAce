"""What the challenge router logs.

Each fallback of the challenge and leaderboard routes logs one line through
the module's logger and still answers as before; the healthy paths log
nothing.
"""

import logging
from datetime import UTC, datetime

USER_A = "00000000-0000-4000-8000-00000000000a"
USER_B = "00000000-0000-4000-8000-00000000000b"
LOGGER = "routers.challenge_router"

# Problem 1 in dataset/leetcode-problems.csv is Two Sum (Easy, first topic Array).
EASY = 1
MEDIUM = 2

TABLE_ERROR = RuntimeError('relation "public.challenges" does not exist')
UPDATE_ERROR = RuntimeError("canceling statement due to statement timeout")
STREAK_ERROR = RuntimeError("function public.refresh_user_streak(uuid) does not exist")
LEADERBOARD_ERROR = RuntimeError("function public.get_leaderboard(text, integer) does not exist")

# Long past, so a 30-minute challenge started then has run out.
EXPIRED_START = "2026-11-01T10:00:00+00:00"


def seed_challenge(supabase_fake, owner, *, started_at=None, solved=()):
    """An active 30-minute challenge of `owner` on an Easy and a Medium problem."""
    [row] = supabase_fake.seed(
        "challenges",
        [
            {
                "user_id": owner,
                "roadmap_id": None,
                "title": "Array, Mixed, 30m",
                "problem_ids": [EASY, MEDIUM],
                "focus_topics": ["Array"],
                "difficulty": "mixed",
                "duration_minutes": 30,
                "status": "active",
                "solved_problem_ids": list(solved),
                "started_at": started_at or datetime.now(UTC).isoformat(),
                "created_at": started_at or datetime.now(UTC).isoformat(),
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


# --- GET /api/challenges


def test_list_returns_the_callers_challenges_and_logs_nothing(client, supabase_fake, auth_header, caplog):
    mine = seed_challenge(supabase_fake, USER_A)
    seed_challenge(supabase_fake, USER_B)

    response = client.get("/api/challenges", headers=auth_header(USER_A))

    assert response.status_code == 200
    challenges = response.json()["challenges"]
    assert [c["id"] for c in challenges] == [mine["id"]]
    assert challenges[0]["status"] == "active"
    assert records(caplog) == []


def test_list_answers_no_challenges_and_logs_a_warning_when_the_table_cannot_be_read(
    client, supabase_fake, auth_header, monkeypatch, caplog
):
    seed_challenge(supabase_fake, USER_A)
    make_table_fail(monkeypatch, supabase_fake, "challenges", TABLE_ERROR)

    response = client.get("/api/challenges", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"challenges": []}
    [record] = records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == 'Challenges: list skipped: relation "public.challenges" does not exist'
    assert record.exc_info is None


# --- GET /api/challenges/stats


def test_stats_count_the_callers_challenges_and_log_nothing(client, supabase_fake, auth_header, caplog):
    seed_challenge(supabase_fake, USER_A)
    seed_challenge(supabase_fake, USER_B)
    seed_challenge(supabase_fake, USER_B)

    response = client.get("/api/challenges/stats", headers=auth_header(USER_A))

    assert response.status_code == 200
    body = response.json()
    assert body["active"] == 1
    assert body["completed"] == 0
    assert body["active_challenge"]["user_id"] == USER_A
    assert records(caplog) == []


def test_stats_answer_zeros_and_log_a_warning_when_the_table_cannot_be_read(
    client, supabase_fake, auth_header, monkeypatch, caplog
):
    seed_challenge(supabase_fake, USER_A)
    make_table_fail(monkeypatch, supabase_fake, "challenges", TABLE_ERROR)

    response = client.get("/api/challenges/stats", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {
        "completed": 0,
        "active": 0,
        "abandoned": 0,
        "best_score": 0,
        "total_points": 0,
        "avg_accuracy": 0,
        "active_challenge": None,
    }
    [record] = records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == 'Challenges: stats skipped: relation "public.challenges" does not exist'
    assert record.exc_info is None


# --- Lazy finalising of a challenge whose time has run out


def test_an_expired_challenge_is_finalised_and_mirrored_without_logging(client, supabase_fake, auth_header, caplog):
    row = seed_challenge(supabase_fake, USER_A, started_at=EXPIRED_START, solved=[EASY])

    response = client.get(f"/api/challenges/{row['id']}", headers=auth_header(USER_A))

    assert response.status_code == 200
    challenge = response.json()["challenge"]
    assert challenge["status"] == "completed"
    assert challenge["score"] == 10
    [completion] = supabase_fake.rows("problem_completions")
    assert completion["user_id"] == USER_A
    assert completion["problem_id"] == EASY
    assert completion["source"] == "challenge"
    assert supabase_fake.rpc_calls == [("refresh_user_streak", {"p_user_id": USER_A})]
    assert records(caplog) == []


def test_a_failed_lazy_finalise_keeps_the_row_and_logs_a_warning(
    client, supabase_fake, auth_header, monkeypatch, caplog
):
    row = seed_challenge(supabase_fake, USER_A, started_at=EXPIRED_START, solved=[EASY])
    make_updates_fail(monkeypatch, supabase_fake, "challenges", UPDATE_ERROR)

    response = client.get("/api/challenges", headers=auth_header(USER_A))

    assert response.status_code == 200
    [challenge] = response.json()["challenges"]
    assert challenge["id"] == row["id"]
    assert challenge["status"] == "active"
    assert supabase_fake.rows("challenges")[0]["status"] == "active"
    assert supabase_fake.rows("problem_completions") == []
    [record] = records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == (
        f"Challenges: lazy finalise skipped for {row['id']}: canceling statement due to statement timeout"
    )
    assert record.exc_info is None


def test_a_failed_mirror_during_lazy_finalise_keeps_the_result_and_logs_only_an_error(
    client, supabase_fake, auth_header, caplog
):
    row = seed_challenge(supabase_fake, USER_A, started_at=EXPIRED_START, solved=[EASY])
    fail_rpc(supabase_fake, "refresh_user_streak", STREAK_ERROR)

    response = client.get(f"/api/challenges/{row['id']}", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json()["challenge"]["status"] == "completed"
    assert supabase_fake.rows("challenges")[0]["status"] == "completed"
    [record] = records(caplog)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "Challenges: completion mirror failed; the challenge result was kept"
    assert record.exc_info[1] is STREAK_ERROR


# --- POST /api/challenges/{id}/complete


def test_a_failed_completion_mirror_keeps_the_result_and_logs_an_error(client, supabase_fake, auth_header, caplog):
    row = seed_challenge(supabase_fake, USER_A, solved=[EASY])
    fail_rpc(supabase_fake, "refresh_user_streak", STREAK_ERROR)

    response = client.post(f"/api/challenges/{row['id']}/complete", json={}, headers=auth_header(USER_A))

    assert response.status_code == 200
    body = response.json()
    assert body["challenge"]["status"] == "completed"
    assert body["result"]["solved"] == 1
    assert body["result"]["base_points"] == 10
    assert supabase_fake.rows("challenges")[0]["status"] == "completed"
    [record] = records(caplog)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "Challenges: completion mirror failed; the challenge result was kept"
    assert record.exc_info[1] is STREAK_ERROR


# --- POST /api/challenges/generate


GENERATE_BODY = {"focus_topics": ["Array"], "difficulty": "easy", "problem_count": 2, "duration_minutes": 30}


def test_generate_stores_the_challenge_for_the_caller_and_logs_nothing(client, supabase_fake, auth_header, caplog):
    response = client.post("/api/challenges/generate", json=GENERATE_BODY, headers=auth_header(USER_A))

    assert response.status_code == 200
    challenge = response.json()["challenge"]
    assert challenge["user_id"] == USER_A
    assert challenge["status"] == "active"
    assert len(challenge["problem_ids"]) == 2
    [stored] = supabase_fake.rows("challenges")
    assert stored["user_id"] == USER_A
    assert records(caplog) == []


def test_generate_answers_503_and_logs_an_error_when_the_insert_fails(
    client, supabase_fake, auth_header, monkeypatch, caplog
):
    make_table_fail(monkeypatch, supabase_fake, "challenges", TABLE_ERROR)

    response = client.post("/api/challenges/generate", json=GENERATE_BODY, headers=auth_header(USER_A))

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Challenges table not available. Apply the latest migration in api/schema.md."
    }
    assert supabase_fake.rows("challenges") == []
    [record] = records(caplog)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "Challenges: insert failed (table missing?)"
    assert record.exc_info[1] is TABLE_ERROR


# --- GET /api/challenges/leaderboard/


def test_leaderboard_ranks_the_entries_and_logs_nothing(client, supabase_fake, auth_header, caplog):
    supabase_fake.rpc_handlers["get_leaderboard"] = lambda params: [
        {"user_id": USER_B, "points": 50},
        {"user_id": USER_A, "points": 10},
    ]

    response = client.get("/api/challenges/leaderboard/?period=month&limit=1", headers=auth_header(USER_A))

    assert response.status_code == 200
    body = response.json()
    assert body["period"] == "month"
    assert [(e["user_id"], e["rank"], e["is_me"]) for e in body["entries"]] == [(USER_B, 1, False), (USER_A, 2, True)]
    assert body["me"]["rank"] == 2
    assert supabase_fake.rpc_calls == [("get_leaderboard", {"p_period": "month", "p_limit": 500})]
    assert records(caplog) == []


def test_leaderboard_answers_no_entries_and_logs_a_warning_when_the_rpc_fails(
    client, supabase_fake, auth_header, caplog
):
    fail_rpc(supabase_fake, "get_leaderboard", LEADERBOARD_ERROR)

    response = client.get("/api/challenges/leaderboard/?period=month", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"period": "month", "entries": [], "me": None}
    [record] = records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == (
        "Leaderboard: RPC unavailable: function public.get_leaderboard(text, integer) does not exist"
    )
    assert record.exc_info is None
