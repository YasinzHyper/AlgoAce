import logging

USER_A = "00000000-0000-4000-8000-00000000000a"
USER_B = "00000000-0000-4000-8000-00000000000b"

LOOKUP_ERROR = RuntimeError('relation "public.roadmap_feedback" does not exist')


def seed_roadmap(supabase_fake, user_id):
    """A two-week roadmap for `user_id` with one task and its progress row."""
    [roadmap] = supabase_fake.seed(
        "roadmaps",
        [
            {
                "user_id": user_id,
                "company": "google",
                "created_at": "2026-11-02T00:00:00Z",
                "user_input": {"goal": "Prepare for interviews", "weeks": 2},
                "roadmap_data": [{"week": 1, "DSA": {"Arrays": "Basic"}}],
            }
        ],
    )
    [task] = supabase_fake.seed(
        "tasks", [{"roadmap_id": roadmap["id"], "week": 1, "lc_problem_ids": [1, 3], "other_topics": []}]
    )
    supabase_fake.seed(
        "progress",
        [
            {
                "roadmap_id": roadmap["id"],
                "task_id": task["id"],
                "user_id": user_id,
                "completed": {"problems": {"1": True, "3": False}, "topics": {}},
                "total_problem_count": 2,
                "completed_problem_count": 1,
            }
        ],
    )
    return roadmap


def seed_feedback(supabase_fake, roadmap_id):
    """Two feedback rows of the caller's and a newer one of another user's, on the same roadmap id."""
    return supabase_fake.seed(
        "roadmap_feedback",
        [
            {"roadmap_id": roadmap_id, "user_id": USER_A, "generated_at": "2026-11-10T00:00:00Z", "feedback": "older"},
            {"roadmap_id": roadmap_id, "user_id": USER_A, "generated_at": "2026-11-12T00:00:00Z", "feedback": "newer"},
            {"roadmap_id": roadmap_id, "user_id": USER_B, "generated_at": "2026-11-14T00:00:00Z", "feedback": "not yours"},
        ],
    )


def make_feedback_lookup_fail(monkeypatch, supabase_fake, error):
    """Make every query on `roadmap_feedback` raise `error`; nothing else changes."""
    real_table = supabase_fake.table

    def table(name):
        query = real_table(name)
        if name == "roadmap_feedback":

            def execute():
                raise error

            query.execute = execute
        return query

    monkeypatch.setattr(supabase_fake, "table", table)


def make_table_fail(monkeypatch, supabase_fake, failing_table, error):
    """Make every query on `failing_table` raise `error`; nothing else changes."""
    real_table = supabase_fake.table

    def table(name):
        query = real_table(name)
        if name == failing_table:

            def execute():
                raise error

            query.execute = execute
        return query

    monkeypatch.setattr(supabase_fake, "table", table)


def analytics_records(caplog):
    return [r for r in caplog.records if r.name == "routers.analytics_router"]


# --- GET /api/analytics/summary


def test_summary_reports_a_failed_query(client, supabase_fake, auth_header, monkeypatch):
    make_table_fail(monkeypatch, supabase_fake, "problem_completions", RuntimeError("database unavailable"))

    response = client.get("/api/analytics/summary", headers=auth_header(USER_A))

    assert response.status_code == 500
    assert response.json() == {"detail": "Error building analytics: database unavailable"}


# --- GET /api/analytics/dashboard


def test_dashboard_shows_the_callers_latest_feedback(client, supabase_fake, auth_header, caplog):
    roadmap = seed_roadmap(supabase_fake, USER_A)
    _, newer, _ = seed_feedback(supabase_fake, roadmap["id"])

    response = client.get("/api/analytics/dashboard", headers=auth_header(USER_A))

    assert response.status_code == 200
    body = response.json()
    assert body["roadmap"]["roadmap_id"] == roadmap["id"]
    assert body["roadmap"]["last_feedback"] == newer
    assert analytics_records(caplog) == []


def test_dashboard_shows_no_feedback_and_logs_a_warning_when_the_lookup_fails(
    client, supabase_fake, auth_header, monkeypatch, caplog
):
    roadmap = seed_roadmap(supabase_fake, USER_A)
    seed_feedback(supabase_fake, roadmap["id"])
    make_feedback_lookup_fail(monkeypatch, supabase_fake, LOOKUP_ERROR)

    response = client.get("/api/analytics/dashboard", headers=auth_header(USER_A))

    assert response.status_code == 200
    body = response.json()
    assert body["roadmap"]["roadmap_id"] == roadmap["id"]
    assert body["roadmap"]["last_feedback"] is None
    assert body["roadmap_count"] == 1
    assert body["next_task"]["roadmap_id"] == roadmap["id"]
    [record] = analytics_records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == (
        'Dashboard: roadmap_feedback lookup skipped: relation "public.roadmap_feedback" does not exist'
    )
    assert record.exc_info is None


def test_dashboard_without_a_roadmap_does_not_look_up_feedback(client, supabase_fake, auth_header, monkeypatch, caplog):
    make_feedback_lookup_fail(monkeypatch, supabase_fake, LOOKUP_ERROR)

    response = client.get("/api/analytics/dashboard", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json()["roadmap"] is None
    assert analytics_records(caplog) == []


def test_dashboard_reports_a_failed_roadmaps_query(client, supabase_fake, auth_header, monkeypatch):
    seed_roadmap(supabase_fake, USER_A)
    make_table_fail(monkeypatch, supabase_fake, "roadmaps", RuntimeError("database unavailable"))

    response = client.get("/api/analytics/dashboard", headers=auth_header(USER_A))

    assert response.status_code == 500
    assert response.json() == {"detail": "Error building dashboard: database unavailable"}


# --- GET /api/analytics/roadmaps


def test_roadmaps_overview_reports_a_failed_query(client, supabase_fake, auth_header, monkeypatch):
    seed_roadmap(supabase_fake, USER_A)
    make_table_fail(monkeypatch, supabase_fake, "roadmaps", RuntimeError("database unavailable"))

    response = client.get("/api/analytics/roadmaps", headers=auth_header(USER_A))

    assert response.status_code == 500
    assert response.json() == {"detail": "Error building roadmap overview: database unavailable"}


# --- GET /api/analytics/roadmap/{roadmap_id}


def test_roadmap_analytics_shows_the_callers_latest_feedback(client, supabase_fake, auth_header, caplog):
    roadmap = seed_roadmap(supabase_fake, USER_A)
    _, newer, _ = seed_feedback(supabase_fake, roadmap["id"])

    response = client.get(f"/api/analytics/roadmap/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json()["last_feedback"] == newer
    assert analytics_records(caplog) == []


def test_roadmap_analytics_shows_no_feedback_and_logs_a_warning_when_the_lookup_fails(
    client, supabase_fake, auth_header, monkeypatch, caplog
):
    roadmap = seed_roadmap(supabase_fake, USER_A)
    seed_feedback(supabase_fake, roadmap["id"])
    make_feedback_lookup_fail(monkeypatch, supabase_fake, LOOKUP_ERROR)

    response = client.get(f"/api/analytics/roadmap/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 200
    body = response.json()
    assert body["roadmap_id"] == roadmap["id"]
    assert body["last_feedback"] is None
    [record] = analytics_records(caplog)
    assert record.levelno == logging.WARNING
    assert record.getMessage() == (
        'Roadmap analytics: roadmap_feedback lookup skipped: relation "public.roadmap_feedback" does not exist'
    )
    assert record.exc_info is None


def test_roadmap_analytics_of_another_users_roadmap_is_not_found(client, supabase_fake, auth_header, caplog):
    roadmap = seed_roadmap(supabase_fake, USER_B)

    response = client.get(f"/api/analytics/roadmap/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == {"detail": "Roadmap not found or not authorized"}
    assert analytics_records(caplog) == []


def test_roadmap_analytics_reports_a_failed_query(client, supabase_fake, auth_header, monkeypatch):
    roadmap = seed_roadmap(supabase_fake, USER_A)
    make_table_fail(monkeypatch, supabase_fake, "roadmaps", RuntimeError("database unavailable"))

    response = client.get(f"/api/analytics/roadmap/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 500
    assert response.json() == {"detail": "Error building roadmap analytics: database unavailable"}
