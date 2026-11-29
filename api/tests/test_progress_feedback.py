"""The two feedback routes when the model's reply has no usable feedback.

A reply with no text (a blocked or empty candidate, where the SDK's
`response.text` is None) and a reply that is not JSON both get a 200 with
the default feedback texts. A reply that parses keeps its own texts.
"""

import json

import pytest

USER_A = "00000000-0000-4000-8000-00000000000a"
MODEL = "gemini-2.5-flash"

TASK_DEFAULTS = {
    "positive": "Good effort on your tasks this week!",
    "negative": "Try to complete more of the pending problems before moving on.",
}
ROADMAP_DEFAULTS = {
    "summary": "Progress snapshot generated.",
    "positive": "Keep up the consistent effort.",
    "negative": "Revisit the weeks that are falling behind schedule.",
}

NO_TEXT = pytest.mark.parametrize("reply", [None, ""], ids=["no-text-part", "empty-text"])
UNPARSABLE = pytest.mark.parametrize("reply", ["not json", "```json\n{\"positive\": \n```"], ids=["prose", "broken-json"])


def seed_roadmap(supabase_fake, owner):
    roadmap = supabase_fake.seed(
        "roadmaps",
        [{"user_id": owner, "company": None, "user_input": {"goal": "Prepare for interviews", "weeks": 2}}],
    )[0]
    task = supabase_fake.seed(
        "tasks",
        [{"roadmap_id": roadmap["id"], "week": 1, "lc_problem_ids": [1, 2], "other_topics": ["Arrays"]}],
    )[0]
    progress = supabase_fake.seed(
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
                "positive_feedback": None,
                "negative_feedback": None,
            }
        ],
    )[0]
    return roadmap, task, progress


def task_feedback(client, auth_header, task_id):
    return client.post(f"/api/progress/task/{task_id}/feedback", headers=auth_header(USER_A))


def roadmap_feedback(client, auth_header, roadmap_id):
    return client.post(f"/api/progress/roadmap/{roadmap_id}/feedback", headers=auth_header(USER_A))


def assert_one_model_call(gemini_fake):
    assert len(gemini_fake.models.calls) == 1
    assert gemini_fake.models.calls[0]["model"] == MODEL


# POST /api/progress/task/{task_id}/feedback


def assert_task_defaults(response, supabase_fake, progress):
    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Feedback generated successfully"
    assert body["focus_areas"] == []
    assert body["progress"]["id"] == progress["id"]
    assert body["progress"]["positive_feedback"] == TASK_DEFAULTS["positive"]
    assert body["progress"]["negative_feedback"] == TASK_DEFAULTS["negative"]
    assert supabase_fake.rows("progress") == [body["progress"]]


@NO_TEXT
def test_task_feedback_uses_the_defaults_when_the_reply_has_no_text(
    reply, client, supabase_fake, gemini_fake, auth_header
):
    _, task, progress = seed_roadmap(supabase_fake, USER_A)
    gemini_fake.models.responses.append(reply)

    response = task_feedback(client, auth_header, task["id"])

    assert_task_defaults(response, supabase_fake, progress)
    assert_one_model_call(gemini_fake)


@UNPARSABLE
def test_task_feedback_uses_the_defaults_when_the_reply_cannot_be_parsed(
    reply, client, supabase_fake, gemini_fake, auth_header
):
    _, task, progress = seed_roadmap(supabase_fake, USER_A)
    gemini_fake.models.responses.append(reply)

    response = task_feedback(client, auth_header, task["id"])

    assert_task_defaults(response, supabase_fake, progress)
    assert_one_model_call(gemini_fake)


def test_task_feedback_saves_the_models_feedback(client, supabase_fake, gemini_fake, auth_header):
    _, task, progress = seed_roadmap(supabase_fake, USER_A)
    gemini_fake.models.responses.append(
        json.dumps({"positive": "Two Sum is done.", "negative": "Add Two Numbers is pending.", "focus_areas": ["Linked List"]})
    )

    response = task_feedback(client, auth_header, task["id"])

    assert response.status_code == 200
    body = response.json()
    assert body["focus_areas"] == ["Linked List"]
    assert body["progress"]["id"] == progress["id"]
    assert body["progress"]["positive_feedback"] == "Two Sum is done."
    assert body["progress"]["negative_feedback"] == "Add Two Numbers is pending."
    assert supabase_fake.rows("progress") == [body["progress"]]
    assert_one_model_call(gemini_fake)


# POST /api/progress/roadmap/{roadmap_id}/feedback


def assert_roadmap_defaults(response, supabase_fake, roadmap):
    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Feedback generated successfully"
    feedback = body["feedback"]
    assert feedback["user_id"] == USER_A
    assert feedback["roadmap_id"] == roadmap["id"]
    assert feedback["summary"] == ROADMAP_DEFAULTS["summary"]
    assert feedback["positive_feedback"] == ROADMAP_DEFAULTS["positive"]
    assert feedback["negative_feedback"] == ROADMAP_DEFAULTS["negative"]
    assert feedback["focus_areas"] == []
    assert supabase_fake.rows("roadmap_feedback") == [feedback]


@NO_TEXT
def test_roadmap_feedback_uses_the_defaults_when_the_reply_has_no_text(
    reply, client, supabase_fake, gemini_fake, auth_header
):
    roadmap, _, _ = seed_roadmap(supabase_fake, USER_A)
    gemini_fake.models.responses.append(reply)

    response = roadmap_feedback(client, auth_header, roadmap["id"])

    assert_roadmap_defaults(response, supabase_fake, roadmap)
    assert_one_model_call(gemini_fake)


@UNPARSABLE
def test_roadmap_feedback_uses_the_defaults_when_the_reply_cannot_be_parsed(
    reply, client, supabase_fake, gemini_fake, auth_header
):
    roadmap, _, _ = seed_roadmap(supabase_fake, USER_A)
    gemini_fake.models.responses.append(reply)

    response = roadmap_feedback(client, auth_header, roadmap["id"])

    assert_roadmap_defaults(response, supabase_fake, roadmap)
    assert_one_model_call(gemini_fake)


def test_roadmap_feedback_after_a_reply_with_no_text_still_has_the_cooldown(
    client, supabase_fake, gemini_fake, auth_header
):
    roadmap, _, _ = seed_roadmap(supabase_fake, USER_A)
    gemini_fake.models.responses.append(None)
    assert roadmap_feedback(client, auth_header, roadmap["id"]).status_code == 200

    response = roadmap_feedback(client, auth_header, roadmap["id"])

    assert response.status_code == 429
    assert response.json()["detail"]["message"] == "Feedback was generated recently; please wait before regenerating."
    assert_one_model_call(gemini_fake)
    assert len(supabase_fake.rows("roadmap_feedback")) == 1


def test_roadmap_feedback_saves_the_models_feedback(client, supabase_fake, gemini_fake, auth_header):
    roadmap, _, _ = seed_roadmap(supabase_fake, USER_A)
    gemini_fake.models.responses.append(
        json.dumps(
            {
                "summary": "Halfway through week 1.",
                "positive": "Two Sum is done.",
                "negative": "Add Two Numbers is pending.",
                "focus_areas": [{"topic": "Linked List", "reason": "Pending", "action": "Solve problem 2"}],
            }
        )
    )

    response = roadmap_feedback(client, auth_header, roadmap["id"])

    assert response.status_code == 200
    feedback = response.json()["feedback"]
    assert feedback["summary"] == "Halfway through week 1."
    assert feedback["positive_feedback"] == "Two Sum is done."
    assert feedback["negative_feedback"] == "Add Two Numbers is pending."
    assert feedback["focus_areas"] == [{"topic": "Linked List", "reason": "Pending", "action": "Solve problem 2"}]
    assert supabase_fake.rows("roadmap_feedback") == [feedback]
    assert_one_model_call(gemini_fake)
