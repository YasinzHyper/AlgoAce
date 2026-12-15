"""How the routers read stored timestamps and deadlines.

The database sends a timestamp with an offset and as many fractional digits
as it needs; other clients write a trailing Z. Every route has to read each
spelling as the same moment, in UTC.
"""

from datetime import UTC, datetime, timedelta

import pytest

USER_A = "00000000-0000-4000-8000-00000000000a"
USER_B = "00000000-0000-4000-8000-00000000000b"

# Problems in dataset/leetcode-problems.csv used below: 1 Two Sum (Easy),
# 2 Add Two Numbers (Medium) and 3 Longest Substring Without Repeating
# Characters (Medium). 1 and 3 share the topic Hash Table.
EASY, MEDIUM, HASH_TABLE = 1, 2, [1, 3]

# A fixed start, long past, so a 30-minute session begun then has run out.
PAST_START = datetime(2026, 11, 1, 10, 0, tzinfo=UTC)

SPELLINGS = pytest.mark.parametrize("suffix", ["Z", "+00:00", ".12345+00:00"], ids=["z", "offset", "fraction"])


def stamp(moment, suffix="+00:00"):
    """`moment` to the second, as the database or another client would spell it."""
    return moment.strftime("%Y-%m-%dT%H:%M:%S") + suffix


def ago(**delta):
    return datetime.now(UTC) - timedelta(**delta)


def seed_roadmap(supabase_fake, owner, *, created_at, deadline=None, problems=()):
    """A four-week roadmap of `owner`, with one task when `problems` are given."""
    [roadmap] = supabase_fake.seed(
        "roadmaps",
        [
            {
                "user_id": owner,
                "company": None,
                "created_at": created_at,
                "user_input": {"goal": "Prepare for interviews", "weeks": 4, "deadline": deadline},
            }
        ],
    )
    if problems:
        supabase_fake.seed("tasks", [{"roadmap_id": roadmap["id"], "week": 1, "lc_problem_ids": list(problems)}])
    return roadmap


def seed_timed(supabase_fake, table, *, started_at, status="active", **columns):
    """A 30-minute challenge or interview session of user A."""
    [row] = supabase_fake.seed(
        table,
        [
            {
                "user_id": USER_A,
                "roadmap_id": None,
                "problem_ids": [EASY, MEDIUM],
                "duration_minutes": 30,
                "status": status,
                "started_at": started_at,
                **columns,
            }
        ],
    )
    return row


# --- Analytics


@SPELLINGS
def test_summary_counts_each_completion_on_its_own_day(suffix, client, supabase_fake, auth_header):
    recent, older = ago(days=2), ago(days=30)
    supabase_fake.seed(
        "problem_completions",
        [
            {"user_id": USER_A, "problem_id": EASY, "topic_name": "Array", "completed_at": stamp(recent, suffix)},
            {"user_id": USER_A, "problem_id": MEDIUM, "topic_name": "Math", "completed_at": stamp(older, suffix)},
            {"user_id": USER_B, "problem_id": 4, "topic_name": "Array", "completed_at": stamp(recent, suffix)},
        ],
    )
    supabase_fake.seed(
        "topic_completions",
        [
            {"user_id": USER_A, "topic_name": "Arrays", "completed_at": stamp(recent, suffix)},
            {"user_id": USER_B, "topic_name": "Graphs", "completed_at": stamp(older, suffix)},
        ],
    )

    response = client.get("/api/analytics/summary", headers=auth_header(USER_A))

    assert response.status_code == 200
    body = response.json()
    assert body["totals"]["problems_solved"] == 2
    assert body["totals"]["solved_this_week"] == 1
    active_days = {day["date"]: day["count"] for day in body["daily_activity"] if day["count"]}
    assert active_days == {recent.date().isoformat(): 2, older.date().isoformat(): 1}


def test_dashboard_shows_the_roadmap_with_the_nearest_deadline_ahead(client, supabase_fake, auth_header):
    def seed(days_to_deadline, created_days_ago):
        deadline = (datetime.now(UTC) + timedelta(days=days_to_deadline)).date().isoformat()
        return seed_roadmap(supabase_fake, USER_A, created_at=stamp(ago(days=created_days_ago)), deadline=deadline)

    seed(days_to_deadline=-5, created_days_ago=1)
    seed(days_to_deadline=40, created_days_ago=2)
    nearest = seed(days_to_deadline=10, created_days_ago=3)

    response = client.get("/api/analytics/dashboard", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json()["roadmap"]["roadmap_id"] == nearest["id"]
    assert response.json()["roadmap_count"] == 3


@SPELLINGS
def test_dashboard_shows_the_newest_roadmap_when_no_deadline_is_ahead(suffix, client, supabase_fake, auth_header):
    seed_roadmap(supabase_fake, USER_A, created_at=stamp(ago(days=9), suffix))
    newest = seed_roadmap(supabase_fake, USER_A, created_at=stamp(ago(days=3), suffix))
    seed_roadmap(supabase_fake, USER_A, created_at=stamp(ago(days=6), suffix))

    response = client.get("/api/analytics/dashboard", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json()["roadmap"]["roadmap_id"] == newest["id"]


@SPELLINGS
def test_roadmaps_overview_measures_pace_from_the_creation_date(suffix, client, supabase_fake, auth_header):
    created_at = stamp(ago(days=17), suffix)
    mine = seed_roadmap(supabase_fake, USER_A, created_at=created_at, problems=HASH_TABLE)
    seed_roadmap(supabase_fake, USER_B, created_at=created_at, problems=HASH_TABLE)

    response = client.get("/api/analytics/roadmaps", headers=auth_header(USER_A))

    assert response.status_code == 200
    roadmaps = response.json()["roadmaps"]
    assert list(roadmaps) == [str(mine["id"])]
    pace = roadmaps[str(mine["id"])]["pace"]
    assert pace["elapsed_weeks"] == 3
    assert pace["status"] == "behind"


# --- Challenges


def test_recommended_challenge_targets_the_callers_newest_roadmap(client, supabase_fake, auth_header):
    seed_roadmap(supabase_fake, USER_A, created_at=stamp(ago(days=40)), problems=[MEDIUM])
    newest = seed_roadmap(supabase_fake, USER_A, created_at=stamp(ago(days=17)), problems=HASH_TABLE)
    seed_roadmap(supabase_fake, USER_B, created_at=stamp(ago(days=1)), problems=[MEDIUM])

    response = client.get("/api/challenges/recommended", headers=auth_header(USER_A))

    assert response.status_code == 200
    recommendation = response.json()["recommendation"]
    assert recommendation["roadmap_id"] == newest["id"]
    assert recommendation["focus_topics"] == ["Hash Table"]
    assert recommendation["pace_status"] == "behind"


def test_recommended_challenge_for_another_users_roadmap_is_not_found(client, supabase_fake, auth_header):
    theirs = seed_roadmap(supabase_fake, USER_B, created_at=stamp(ago(days=1)), problems=HASH_TABLE)

    response = client.get(f"/api/challenges/recommended?roadmap_id={theirs['id']}", headers=auth_header(USER_A))

    assert response.status_code == 404


def test_a_generated_challenge_starts_now_in_utc(client, supabase_fake, auth_header):
    response = client.post("/api/challenges/generate", json={}, headers=auth_header(USER_A))

    assert response.status_code == 200
    started_at = datetime.fromisoformat(supabase_fake.rows("challenges")[0]["started_at"])
    assert started_at.utcoffset() == timedelta(0)
    assert abs(datetime.now(UTC) - started_at) < timedelta(minutes=1)


@SPELLINGS
def test_an_expired_challenge_is_completed_at_the_moment_its_time_ran_out(suffix, client, supabase_fake, auth_header):
    row = seed_timed(
        supabase_fake, "challenges", started_at=stamp(PAST_START, suffix), solved_problem_ids=[EASY]
    )

    response = client.get(f"/api/challenges/{row['id']}", headers=auth_header(USER_A))

    assert response.status_code == 200
    challenge = response.json()["challenge"]
    ran_out = PAST_START + timedelta(minutes=30)
    assert challenge["status"] == "completed"
    assert challenge["completed_at"].startswith("2026-11-01T10:30:00")
    assert challenge["completed_at"].endswith("+00:00")
    assert challenge["expires_at_epoch"] == pytest.approx(ran_out.timestamp(), abs=1)


@SPELLINGS
def test_completing_a_challenge_scores_the_time_since_it_started(suffix, client, supabase_fake, auth_header):
    row = seed_timed(
        supabase_fake, "challenges", started_at=stamp(ago(minutes=15), suffix), solved_problem_ids=[MEDIUM]
    )

    response = client.post(f"/api/challenges/{row['id']}/complete", json={}, headers=auth_header(USER_A))

    assert response.status_code == 200
    # 25 points, and half the time left gives half of the 50% bonus.
    assert response.json()["result"]["base_points"] == 25
    assert response.json()["result"]["time_bonus"] == 6
    completed_at = datetime.fromisoformat(response.json()["challenge"]["completed_at"])
    assert completed_at.utcoffset() == timedelta(0)
    assert abs(datetime.now(UTC) - completed_at) < timedelta(minutes=1)


# --- Interviews


@SPELLINGS
def test_a_running_interview_shows_when_it_ends(suffix, client, supabase_fake, auth_header):
    started = ago(minutes=5)
    row = seed_timed(supabase_fake, "interview_sessions", started_at=stamp(started, suffix))

    response = client.get(f"/api/interviews/{row['id']}", headers=auth_header(USER_A))

    assert response.status_code == 200
    session = response.json()["session"]
    assert session["status"] == "active"
    assert session["expires_at_epoch"] == pytest.approx((started + timedelta(minutes=30)).timestamp(), abs=1)


@SPELLINGS
def test_an_interview_left_open_is_abandoned(suffix, client, supabase_fake, auth_header):
    row = seed_timed(supabase_fake, "interview_sessions", started_at=stamp(PAST_START, suffix))

    response = client.get(f"/api/interviews/{row['id']}", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json()["session"]["status"] == "abandoned"
    assert supabase_fake.rows("interview_sessions")[0]["status"] == "abandoned"


# --- Roadmap feedback


@SPELLINGS
def test_roadmap_feedback_waits_five_minutes_after_the_last_one(
    suffix, client, supabase_fake, gemini_fake, auth_header
):
    roadmap = seed_roadmap(supabase_fake, USER_A, created_at=stamp(ago(days=17)), problems=HASH_TABLE)
    [last] = supabase_fake.seed(
        "roadmap_feedback",
        [{"roadmap_id": roadmap["id"], "user_id": USER_A, "generated_at": stamp(ago(minutes=2), suffix)}],
    )
    url = f"/api/progress/roadmap/{roadmap['id']}/feedback"

    refused = client.post(url, headers=auth_header(USER_A))

    assert refused.status_code == 429
    assert refused.json()["detail"]["retry_after_seconds"] == pytest.approx(180, abs=30)
    assert gemini_fake.models.calls == []

    supabase_fake.table("roadmap_feedback").update({"generated_at": stamp(ago(minutes=6), suffix)}).eq(
        "id", last["id"]
    ).execute()
    gemini_fake.models.responses.append('{"summary": "On the way."}')

    allowed = client.post(url, headers=auth_header(USER_A))

    assert allowed.status_code == 200
    assert len(gemini_fake.models.calls) == 1
