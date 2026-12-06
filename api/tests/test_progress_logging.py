"""What the progress router logs, and that it logs no model reply.

Each fallback of the progress and feedback routes logs one line through the
module's logger and still answers as before. A reply from the model is
logged by its length only, never by its text.
"""

import json
import logging

from routers import progress_router

USER_A = "00000000-0000-4000-8000-00000000000a"
USER_B = "00000000-0000-4000-8000-00000000000b"
LOGGER = "routers.progress_router"

# Prose that echoes the learner's goal: none of it may reach the log.
PROSE_REPLY = "Sorry, I cannot coach Prepare for interviews today"
TABLE_ERROR = RuntimeError('relation "public.roadmap_feedback" does not exist')
INTERVIEW_ERROR = RuntimeError('relation "public.interview_sessions" does not exist')
STREAK_ERROR = RuntimeError("function public.refresh_user_streak(uuid) does not exist")


def seed_roadmap(supabase_fake, owner):
    """A two-week roadmap of `owner` with one task, one of its two problems solved."""
    [roadmap] = supabase_fake.seed(
        "roadmaps",
        [{"user_id": owner, "company": None, "user_input": {"goal": "Prepare for interviews", "weeks": 2}}],
    )
    [task] = supabase_fake.seed(
        "tasks",
        [{"roadmap_id": roadmap["id"], "week": 1, "lc_problem_ids": [1, 2], "other_topics": ["Arrays"]}],
    )
    [progress] = supabase_fake.seed(
        "progress",
        [
            {
                "task_id": task["id"],
                "roadmap_id": roadmap["id"],
                "user_id": owner,
                "completed": {"problems": {"1": True, "2": False}, "topics": {"Arrays": False}},
                "total_problem_count": 2,
                "completed_problem_count": 1,
                "completion_percentage": 50,
            }
        ],
    )
    return roadmap, task, progress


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


def records(caplog):
    return [r for r in caplog.records if r.name == LOGGER]


def messages(caplog):
    return [(r.levelno, r.getMessage()) for r in records(caplog)]


def task_feedback(client, auth_header, task_id):
    return client.post(f"/api/progress/task/{task_id}/feedback", headers=auth_header(USER_A))


def roadmap_feedback(client, auth_header, roadmap_id):
    return client.post(f"/api/progress/roadmap/{roadmap_id}/feedback", headers=auth_header(USER_A))


ROADMAP_REPLY = json.dumps(
    {"summary": "On track.", "positive": "Two Sum is done.", "negative": "One left.", "focus_areas": []}
)


# --- extract_json_str


def test_a_parsed_reply_is_logged_by_its_length_at_debug_only(caplog):
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    payload = '{"positive": "Prepare for interviews"}'  # 38 characters

    assert progress_router.extract_json_str(f"```json\n{payload}\n```") == {"positive": "Prepare for interviews"}

    assert messages(caplog) == [(logging.DEBUG, "Model reply after cleaning: 38 characters")]
    assert "Prepare for interviews" not in caplog.text


def test_a_reply_that_is_not_json_logs_a_warning_with_the_reason(caplog):
    result = progress_router.extract_json_str(PROSE_REPLY)

    assert result == {"error": "Invalid JSON: Expecting value: line 1 column 1 (char 0)"}
    [record] = records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == "Model reply is not valid JSON: Expecting value: line 1 column 1 (char 0)"
    assert record.exc_info is None
    assert "Prepare for interviews" not in caplog.text


def test_a_reply_that_cannot_be_processed_logs_an_error_with_the_exception(caplog):
    result = progress_router.extract_json_str(None)

    assert result["error"].startswith("Failed to process feedback: ")
    [record] = records(caplog)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "Could not process the model reply"
    assert record.exc_info[0] is TypeError


# --- POST /api/progress/task/{task_id}/feedback


def test_task_feedback_from_a_usable_reply_logs_nothing_above_debug(client, supabase_fake, gemini_fake, auth_header, caplog):
    _, task, _ = seed_roadmap(supabase_fake, USER_A)
    gemini_fake.models.responses.append(json.dumps({"positive": "Two Sum is done.", "negative": "One left."}))

    response = task_feedback(client, auth_header, task["id"])

    assert response.status_code == 200
    assert response.json()["progress"]["positive_feedback"] == "Two Sum is done."
    assert records(caplog) == []


def test_task_feedback_logs_the_length_of_an_unparsable_reply_not_its_text(
    client, supabase_fake, gemini_fake, auth_header, caplog
):
    _, task, _ = seed_roadmap(supabase_fake, USER_A)
    gemini_fake.models.responses.append(PROSE_REPLY)

    response = task_feedback(client, auth_header, task["id"])

    assert response.status_code == 200
    assert response.json()["progress"]["positive_feedback"] == "Good effort on your tasks this week!"
    assert messages(caplog) == [
        (logging.WARNING, "Model reply is not valid JSON: Expecting value: line 1 column 1 (char 0)"),
        (logging.WARNING, f"Task feedback: unparsable model reply ({len(PROSE_REPLY)} characters), using the default texts"),
    ]
    assert PROSE_REPLY not in caplog.text
    assert "Prepare for interviews" not in caplog.text


def test_task_feedback_logs_a_reply_that_is_json_but_not_an_object(
    client, supabase_fake, gemini_fake, auth_header, caplog
):
    _, task, _ = seed_roadmap(supabase_fake, USER_A)
    gemini_fake.models.responses.append('["a"]')

    response = task_feedback(client, auth_header, task["id"])

    assert response.status_code == 200
    assert response.json()["progress"]["negative_feedback"] == (
        "Try to complete more of the pending problems before moving on."
    )
    assert messages(caplog) == [
        (logging.WARNING, "Task feedback: unparsable model reply (5 characters), using the default texts"),
    ]


# --- GET /api/progress/roadmap/{roadmap_id}/feedback


def test_saved_roadmap_feedback_is_the_callers_latest_and_logs_nothing(client, supabase_fake, auth_header, caplog):
    roadmap, _, _ = seed_roadmap(supabase_fake, USER_A)
    _, newer, _ = supabase_fake.seed(
        "roadmap_feedback",
        [
            {"roadmap_id": roadmap["id"], "user_id": USER_A, "generated_at": "2026-11-10T00:00:00+00:00"},
            {"roadmap_id": roadmap["id"], "user_id": USER_A, "generated_at": "2026-11-12T00:00:00+00:00"},
            {"roadmap_id": roadmap["id"], "user_id": USER_B, "generated_at": "2026-11-14T00:00:00+00:00"},
        ],
    )

    response = client.get(f"/api/progress/roadmap/{roadmap['id']}/feedback", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"feedback": newer}
    assert records(caplog) == []


def test_saved_roadmap_feedback_is_null_and_logs_a_warning_when_the_lookup_fails(
    client, supabase_fake, auth_header, monkeypatch, caplog
):
    roadmap, _, _ = seed_roadmap(supabase_fake, USER_A)
    make_table_fail(monkeypatch, supabase_fake, "roadmap_feedback", TABLE_ERROR)

    response = client.get(f"/api/progress/roadmap/{roadmap['id']}/feedback", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"feedback": None}
    [record] = records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == (
        'Roadmap feedback: roadmap_feedback lookup skipped: relation "public.roadmap_feedback" does not exist'
    )
    assert record.exc_info is None


# --- POST /api/progress/roadmap/{roadmap_id}/feedback


def test_roadmap_feedback_from_a_usable_reply_logs_nothing(client, supabase_fake, gemini_fake, auth_header, caplog):
    roadmap, _, _ = seed_roadmap(supabase_fake, USER_A)
    supabase_fake.seed(
        "interview_sessions",
        [
            {
                "user_id": USER_A,
                "status": "completed",
                "interview_type": "dsa",
                "overall_score": 70,
                "feedback": {"improvements": ["Explain the complexity"]},
                "completed_at": "2026-11-12T00:00:00+00:00",
            }
        ],
    )
    gemini_fake.models.responses.append(ROADMAP_REPLY)

    response = roadmap_feedback(client, auth_header, roadmap["id"])

    assert response.status_code == 200
    assert response.json()["feedback"]["summary"] == "On track."
    assert len(supabase_fake.rows("roadmap_feedback")) == 1
    assert "Explain the complexity" in gemini_fake.models.calls[0]["contents"]
    assert records(caplog) == []


def test_roadmap_feedback_logs_the_length_of_an_unparsable_reply_not_its_text(
    client, supabase_fake, gemini_fake, auth_header, caplog
):
    roadmap, _, _ = seed_roadmap(supabase_fake, USER_A)
    gemini_fake.models.responses.append(PROSE_REPLY)

    response = roadmap_feedback(client, auth_header, roadmap["id"])

    assert response.status_code == 200
    assert response.json()["feedback"]["summary"] == "Progress snapshot generated."
    assert messages(caplog) == [
        (logging.WARNING, "Model reply is not valid JSON: Expecting value: line 1 column 1 (char 0)"),
        (
            logging.WARNING,
            f"Roadmap feedback: unparsable model reply ({len(PROSE_REPLY)} characters), using the default texts",
        ),
    ]
    assert PROSE_REPLY not in caplog.text
    assert "Prepare for interviews" not in caplog.text


def test_roadmap_feedback_without_its_table_logs_the_skipped_cooldown_and_save(
    client, supabase_fake, gemini_fake, auth_header, monkeypatch, caplog
):
    roadmap, _, _ = seed_roadmap(supabase_fake, USER_A)
    make_table_fail(monkeypatch, supabase_fake, "roadmap_feedback", TABLE_ERROR)
    gemini_fake.models.responses.append(ROADMAP_REPLY)

    response = roadmap_feedback(client, auth_header, roadmap["id"])

    assert response.status_code == 200
    feedback = response.json()["feedback"]
    assert feedback["summary"] == "On track."
    assert "id" not in feedback
    assert supabase_fake.tables.get("roadmap_feedback", []) == []
    assert len(gemini_fake.models.calls) == 1
    assert messages(caplog) == [
        (logging.WARNING, 'Roadmap feedback: cooldown check skipped: relation "public.roadmap_feedback" does not exist'),
        (
            logging.WARNING,
            'Roadmap feedback: roadmap_feedback persist skipped: relation "public.roadmap_feedback" does not exist',
        ),
    ]
    assert all(r.exc_info is None for r in records(caplog))


def test_roadmap_feedback_logs_a_warning_when_the_interview_context_fails(
    client, supabase_fake, gemini_fake, auth_header, monkeypatch, caplog
):
    roadmap, _, _ = seed_roadmap(supabase_fake, USER_A)
    make_table_fail(monkeypatch, supabase_fake, "interview_sessions", INTERVIEW_ERROR)
    gemini_fake.models.responses.append(ROADMAP_REPLY)

    response = roadmap_feedback(client, auth_header, roadmap["id"])

    assert response.status_code == 200
    assert response.json()["feedback"]["summary"] == "On track."
    assert len(supabase_fake.rows("roadmap_feedback")) == 1
    assert "Latest mock interview" not in gemini_fake.models.calls[0]["contents"]
    [record] = records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == (
        'Roadmap feedback: interview context skipped: relation "public.interview_sessions" does not exist'
    )
    assert record.exc_info is None


# --- PUT /api/progress/task/{task_id}/complete


def complete_problem(client, auth_header, task_id):
    return client.put(
        f"/api/progress/task/{task_id}/complete",
        json={"type": "problem", "id": "2", "completed": True},
        headers=auth_header(USER_A),
    )


def test_completing_a_problem_records_the_event_and_logs_nothing(client, supabase_fake, auth_header, caplog):
    roadmap, task, _ = seed_roadmap(supabase_fake, USER_A)

    response = complete_problem(client, auth_header, task["id"])

    assert response.status_code == 200
    assert response.json()["progress"]["completed_problem_count"] == 2
    [event] = supabase_fake.rows("problem_completions")
    assert (event["user_id"], event["roadmap_id"], event["task_id"], event["problem_id"]) == (
        USER_A, roadmap["id"], task["id"], 2
    )
    assert supabase_fake.rpc_calls == [("refresh_user_streak", {"p_user_id": USER_A})]
    assert records(caplog) == []


def test_a_failed_completion_event_sync_keeps_the_update_and_logs_an_error(client, supabase_fake, auth_header, caplog):
    _, task, _ = seed_roadmap(supabase_fake, USER_A)

    def fail(params):
        raise STREAK_ERROR

    supabase_fake.rpc_handlers["refresh_user_streak"] = fail

    response = complete_problem(client, auth_header, task["id"])

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Progress updated successfully"
    assert body["progress"]["completed"]["problems"] == {"1": True, "2": True}
    assert supabase_fake.rows("progress") == [body["progress"]]
    [record] = records(caplog)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "Completion event sync failed; the progress update was kept"
    assert record.exc_info[1] is STREAK_ERROR
