"""What roadmap generation logs, and that it logs no model reply.

The roadmap tool logs a reply from the model by its length only, at debug,
and a reply it cannot use or a failed model call at error. The generate
route logs one line for a roadmap it has saved: its id and its number of
weeks, not its contents.
"""

import json
import logging

import tools

USER_A = "00000000-0000-4000-8000-00000000000a"
TOOLS_LOGGER = "tools"
ROUTER_LOGGER = "routers.roadmap_router"

# Sent to the model in the goal and returned in every reply below: none of it
# may reach the log.
MARKER = "Quokka Systems"
GOAL = f"Get ready for interviews at {MARKER}"
USER_INPUT = {"goal": GOAL, "weeks": 3, "weekly_hours": 2, "current_knowledge": {}}
GENERATE_BODY = {"goal": GOAL, "weekly_hours": 2, "weeks": 3}

# A reply whose weeks all have topics that the dataset knows. The marker is a
# non-DSA topic, which is saved with the tasks and plays no part in choosing
# the problems. Three weeks, so that the week count differs from the number
# of keys in the reply.
ROADMAP_REPLY = {
    "company": "google",
    "roadmap_data": [
        {"week": 1, "DSA": {"Arrays": "Basic"}, "Other": {MARKER: "Basic"}},
        {"week": 2, "DSA": {"Graphs": "Advanced"}},
        {"week": 3, "DSA": {"Strings": "Intermediate"}},
    ],
}
PAYLOAD = json.dumps(ROADMAP_REPLY)
FENCED_REPLY = f"```json\n{PAYLOAD}\n```"
PROSE_REPLY = f"Sorry, I cannot plan for {MARKER} today"
NOT_JSON = "Expecting value: line 1 column 1 (char 0)"


def records(caplog, logger):
    return [r for r in caplog.records if r.name == logger]


def messages(caplog, logger):
    return [(r.levelno, r.getMessage()) for r in records(caplog, logger)]


def generate(client, auth_header):
    return client.post("/api/roadmap/generate", json=GENERATE_BODY, headers=auth_header(USER_A))


def make_tasks_insert_fail(monkeypatch, supabase_fake):
    """Make every insert into `tasks` raise; other tables work as before."""
    real_table = supabase_fake.table

    def table(name):
        query = real_table(name)
        if name == "tasks":

            def insert(rows):
                raise RuntimeError("tasks insert failed")

            query.insert = insert
        return query

    monkeypatch.setattr(supabase_fake, "table", table)


# --- extract_json_str


def test_a_parsed_reply_is_logged_by_its_length_at_debug_only(caplog):
    caplog.set_level(logging.DEBUG, logger=TOOLS_LOGGER)

    assert tools.extract_json_str(FENCED_REPLY) == ROADMAP_REPLY

    assert messages(caplog, TOOLS_LOGGER) == [
        (logging.DEBUG, f"Roadmap reply after cleaning: {len(PAYLOAD)} characters"),
    ]
    assert MARKER not in caplog.text


def test_a_reply_that_is_not_json_logs_an_error_with_the_reason(caplog):
    caplog.set_level(logging.INFO, logger=TOOLS_LOGGER)

    result = tools.extract_json_str(PROSE_REPLY)

    assert result == {"error": f"Invalid JSON: {NOT_JSON}"}
    [record] = records(caplog, TOOLS_LOGGER)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "Roadmap reply is not valid JSON"
    assert record.exc_info[0] is json.JSONDecodeError
    assert str(record.exc_info[1]) == NOT_JSON
    # The traceback names the reason, not the reply.
    assert f"JSONDecodeError: {NOT_JSON}" in caplog.text
    assert MARKER not in caplog.text


def test_a_reply_that_cannot_be_processed_logs_an_error_with_the_exception(caplog):
    caplog.set_level(logging.INFO, logger=TOOLS_LOGGER)

    result = tools.extract_json_str(None)

    assert result["error"].startswith("Failed to process roadmap: ")
    [record] = records(caplog, TOOLS_LOGGER)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "Could not process the roadmap reply"
    assert record.exc_info[0] is TypeError


# --- RoadmapTool


def test_a_roadmap_reply_is_logged_by_its_length_at_debug_only(gemini_fake, caplog):
    caplog.set_level(logging.DEBUG, logger=TOOLS_LOGGER)
    gemini_fake.models.responses = [f"  {FENCED_REPLY}\n"]

    assert tools.RoadmapTool()._run(USER_INPUT) == ROADMAP_REPLY

    assert MARKER in gemini_fake.models.calls[0]["contents"]
    assert messages(caplog, TOOLS_LOGGER) == [
        (logging.DEBUG, f"Roadmap reply: {len(FENCED_REPLY)} characters"),
        (logging.DEBUG, f"Roadmap reply after cleaning: {len(PAYLOAD)} characters"),
    ]
    assert MARKER not in caplog.text


def test_a_failed_model_call_logs_an_error_with_the_exception(gemini_fake, caplog):
    caplog.set_level(logging.INFO, logger=TOOLS_LOGGER)
    gemini_fake.models.responses = [RuntimeError("model unavailable")]

    result = tools.RoadmapTool()._run(USER_INPUT)

    assert result == {"error": "Failed to generate roadmap: model unavailable"}
    [record] = records(caplog, TOOLS_LOGGER)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "Roadmap generation failed"
    assert repr(record.exc_info[1]) == "RuntimeError('model unavailable')"
    assert MARKER not in caplog.text


def test_a_reply_without_text_logs_an_error_with_the_exception(gemini_fake, caplog):
    caplog.set_level(logging.INFO, logger=TOOLS_LOGGER)
    gemini_fake.models.responses = [None]

    result = tools.RoadmapTool()._run(USER_INPUT)

    assert result["error"].startswith("Failed to generate roadmap: ")
    [record] = records(caplog, TOOLS_LOGGER)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "Roadmap generation failed"
    assert record.exc_info[0] is AttributeError


# --- POST /api/roadmap/generate


def test_a_generated_roadmap_is_logged_by_its_id_and_weeks_only(client, supabase_fake, gemini_fake, auth_header, caplog, capsys):
    caplog.set_level(logging.DEBUG, logger=TOOLS_LOGGER)
    caplog.set_level(logging.DEBUG, logger=ROUTER_LOGGER)
    gemini_fake.models.responses = [PAYLOAD]

    response = generate(client, auth_header)

    assert response.status_code == 200
    assert response.json() == ROADMAP_REPLY
    [roadmap] = supabase_fake.rows("roadmaps")
    assert roadmap["user_id"] == USER_A
    assert len(supabase_fake.rows("tasks")) == 3
    assert messages(caplog, ROUTER_LOGGER) == [(logging.INFO, f"Roadmap {roadmap['id']} generated: 3 weeks")]
    assert messages(caplog, TOOLS_LOGGER) == [
        (logging.DEBUG, f"Roadmap reply: {len(PAYLOAD)} characters"),
        (logging.DEBUG, f"Roadmap reply after cleaning: {len(PAYLOAD)} characters"),
    ]
    assert MARKER not in caplog.text
    assert MARKER not in capsys.readouterr().out


def test_a_reply_that_is_not_json_fails_the_request_with_one_error_line(client, supabase_fake, gemini_fake, auth_header, caplog):
    caplog.set_level(logging.INFO, logger=TOOLS_LOGGER)
    caplog.set_level(logging.INFO, logger=ROUTER_LOGGER)
    gemini_fake.models.responses = [PROSE_REPLY]

    response = generate(client, auth_header)

    assert response.status_code == 500
    assert response.json() == {"detail": f"Invalid JSON: {NOT_JSON}"}
    assert supabase_fake.rows("roadmaps") == []
    assert messages(caplog, TOOLS_LOGGER) == [(logging.ERROR, "Roadmap reply is not valid JSON")]
    assert messages(caplog, ROUTER_LOGGER) == []
    assert MARKER not in caplog.text


def test_a_roadmap_that_could_not_be_saved_is_not_logged_as_generated(client, supabase_fake, gemini_fake, auth_header, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG, logger=ROUTER_LOGGER)
    make_tasks_insert_fail(monkeypatch, supabase_fake)
    gemini_fake.models.responses = [PAYLOAD]

    response = generate(client, auth_header)

    assert response.status_code == 500
    assert response.json() == {"detail": "Error generating recommendations: tasks insert failed"}
    assert supabase_fake.rows("roadmaps") == []
    assert messages(caplog, ROUTER_LOGGER) == []
