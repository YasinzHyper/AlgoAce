"""Status codes of the problem routes that look up a roadmap or one of its weeks.

A 4xx raised inside one of these handlers must reach the client as that 4xx,
not as a 500 that wraps it. Another user's roadmap answers 404, like a
missing one, and is left as it was. A failed query answers 500 and says what
failed.
"""

import pytest

from services import problem_service

USER_A = "00000000-0000-4000-8000-00000000000a"
USER_B = "00000000-0000-4000-8000-00000000000b"
MISSING_ID = 999_999
NOT_FOUND = {"detail": "Roadmap not found or not authorized"}
NO_WEEK = {"detail": "Task not found for the specified week"}
DATABASE_ERROR = RuntimeError("database unavailable")


def seed_roadmap(supabase_fake, owner, weeks=(1, 2)):
    roadmap = supabase_fake.seed("roadmaps", [{"user_id": owner, "company": None}])[0]
    tasks = supabase_fake.seed(
        "tasks",
        [
            {"roadmap_id": roadmap["id"], "week": week, "lc_problem_ids": [week * 10], "other_topics": []}
            for week in weeks
        ],
    )
    return roadmap, tasks


# GET /api/problems/{roadmap_id}


def test_list_tasks_is_404_for_a_roadmap_that_does_not_exist(client, auth_header):
    response = client.get(f"/api/problems/{MISSING_ID}", headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_list_tasks_is_404_for_another_users_roadmap(client, supabase_fake, auth_header):
    roadmap, _ = seed_roadmap(supabase_fake, USER_B)

    response = client.get(f"/api/problems/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_list_tasks_returns_the_roadmaps_tasks(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_A)
    seed_roadmap(supabase_fake, USER_A, weeks=(1,))

    response = client.get(f"/api/problems/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"tasks": tasks}


def test_list_tasks_reports_a_failed_query(client, supabase_fake, auth_header):
    roadmap, _ = seed_roadmap(supabase_fake, USER_A)
    supabase_fake.table_errors["tasks"] = DATABASE_ERROR

    response = client.get(f"/api/problems/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 500
    assert response.json() == {"detail": "Error fetching tasks: database unavailable"}


# GET /api/problems/{roadmap_id}/week/{week}


def test_get_week_is_404_for_another_users_roadmap(client, supabase_fake, auth_header):
    roadmap, _ = seed_roadmap(supabase_fake, USER_B)

    response = client.get(f"/api/problems/{roadmap['id']}/week/1", headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_get_week_is_404_for_a_week_the_roadmap_does_not_have(client, supabase_fake, auth_header):
    roadmap, _ = seed_roadmap(supabase_fake, USER_A, weeks=(1, 2))

    response = client.get(f"/api/problems/{roadmap['id']}/week/3", headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == NO_WEEK


def test_get_week_returns_that_weeks_task(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_A, weeks=(1, 2))

    response = client.get(f"/api/problems/{roadmap['id']}/week/2", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"task": tasks[1]}


def test_get_week_reports_a_failed_query(client, supabase_fake, auth_header):
    roadmap, _ = seed_roadmap(supabase_fake, USER_A)
    supabase_fake.table_errors["tasks"] = DATABASE_ERROR

    response = client.get(f"/api/problems/{roadmap['id']}/week/1", headers=auth_header(USER_A))

    assert response.status_code == 500
    assert response.json() == {"detail": "Error fetching task: database unavailable"}


# DELETE /api/problems/{roadmap_id}


def test_delete_all_is_404_for_another_users_roadmap_and_deletes_nothing(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_B)

    response = client.delete(f"/api/problems/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == NOT_FOUND
    assert supabase_fake.rows("tasks") == tasks


def test_delete_all_deletes_the_roadmaps_tasks(client, supabase_fake, auth_header):
    roadmap, _ = seed_roadmap(supabase_fake, USER_A)
    _, other_tasks = seed_roadmap(supabase_fake, USER_A, weeks=(1,))

    response = client.delete(f"/api/problems/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"message": "All tasks deleted successfully"}
    assert supabase_fake.rows("tasks") == other_tasks


def test_delete_all_reports_a_failed_query_and_deletes_nothing(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_A)
    supabase_fake.table_errors["tasks"] = DATABASE_ERROR

    response = client.delete(f"/api/problems/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 500
    assert response.json() == {"detail": "Error deleting tasks: database unavailable"}
    assert supabase_fake.rows("tasks") == tasks


# DELETE /api/problems/{roadmap_id}/week/{week}


def test_delete_week_is_404_for_another_users_roadmap_and_deletes_nothing(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_B)

    response = client.delete(f"/api/problems/{roadmap['id']}/week/1", headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == NOT_FOUND
    assert supabase_fake.rows("tasks") == tasks


def test_delete_week_is_404_for_a_week_the_roadmap_does_not_have(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_A, weeks=(1, 2))

    response = client.delete(f"/api/problems/{roadmap['id']}/week/3", headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == NO_WEEK
    assert supabase_fake.rows("tasks") == tasks


def test_delete_week_deletes_only_that_week(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_A, weeks=(1, 2))

    response = client.delete(f"/api/problems/{roadmap['id']}/week/1", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"message": "Tasks for week 1 deleted successfully"}
    assert supabase_fake.rows("tasks") == [tasks[1]]


def test_delete_week_reports_a_failed_query_and_deletes_nothing(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_A)
    supabase_fake.table_errors["tasks"] = DATABASE_ERROR

    response = client.delete(f"/api/problems/{roadmap['id']}/week/1", headers=auth_header(USER_A))

    assert response.status_code == 500
    assert response.json() == {"detail": "Error deleting task: database unavailable"}
    assert supabase_fake.rows("tasks") == tasks


# PUT /api/problems/{roadmap_id}/week/{week}

NEW_WEEK = {"lc_problem_ids": ["7", "8"], "other_topics": ["Operating Systems"]}


def test_update_week_is_404_for_another_users_roadmap_and_changes_nothing(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_B)

    response = client.put(f"/api/problems/{roadmap['id']}/week/1", json=NEW_WEEK, headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == NOT_FOUND
    assert supabase_fake.rows("tasks") == tasks


def test_update_week_is_404_for_a_week_the_roadmap_does_not_have(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_A, weeks=(1, 2))

    response = client.put(f"/api/problems/{roadmap['id']}/week/3", json=NEW_WEEK, headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == NO_WEEK
    assert supabase_fake.rows("tasks") == tasks


def test_update_week_replaces_that_weeks_problems(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_A, weeks=(1, 2))

    response = client.put(f"/api/problems/{roadmap['id']}/week/1", json=NEW_WEEK, headers=auth_header(USER_A))

    assert response.status_code == 200
    updated = {**tasks[0], **NEW_WEEK}
    assert response.json() == {"task": updated}
    assert supabase_fake.rows("tasks") == [updated, tasks[1]]


def test_update_week_reports_a_failed_query_and_changes_nothing(client, supabase_fake, auth_header):
    roadmap, tasks = seed_roadmap(supabase_fake, USER_A)
    supabase_fake.table_errors["tasks"] = DATABASE_ERROR

    response = client.put(f"/api/problems/{roadmap['id']}/week/1", json=NEW_WEEK, headers=auth_header(USER_A))

    assert response.status_code == 500
    assert response.json() == {"detail": "Error updating task: database unavailable"}
    assert supabase_fake.rows("tasks") == tasks


# POST /api/problems/recommend/{roadmap_id}

ROADMAP_NOT_FOUND = {"detail": "Roadmap not found"}
ROADMAP_DATA = [{"week": 1, "DSA": {"Arrays": "Basic"}}, {"week": 2, "DSA": {"Graphs": "Advanced"}}]
RECOMMENDATIONS = [{"week": 1, "problems": [1]}, {"week": 2, "problems": [200]}]


def seed_full_roadmap(supabase_fake, owner):
    """A roadmap with its plan, a task per week and a progress row per task."""
    roadmap = supabase_fake.seed(
        "roadmaps", [{"user_id": owner, "company": "Google", "roadmap_data": ROADMAP_DATA}]
    )[0]
    tasks = supabase_fake.seed(
        "tasks",
        [
            {"roadmap_id": roadmap["id"], "week": week, "lc_problem_ids": [week * 10], "other_topics": []}
            for week in (1, 2)
        ],
    )
    progress = supabase_fake.seed(
        "progress",
        [{"roadmap_id": roadmap["id"], "task_id": task["id"], "user_id": owner} for task in tasks],
    )
    return roadmap, tasks, progress


@pytest.fixture
def recommendation_calls(monkeypatch):
    """Replace the step that replaces a roadmap's tasks with one that records its arguments."""
    calls = []

    def record(**kwargs):
        calls.append(kwargs)
        return RECOMMENDATIONS

    monkeypatch.setattr(problem_service, "generate_and_save_recommendations", record)
    return calls


def test_recommend_is_404_for_a_roadmap_that_does_not_exist(client, auth_header, recommendation_calls):
    response = client.post(f"/api/problems/recommend/{MISSING_ID}", headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == ROADMAP_NOT_FOUND
    assert recommendation_calls == []


def test_recommend_is_404_for_another_users_roadmap_and_changes_nothing(
    client, supabase_fake, auth_header, recommendation_calls
):
    roadmap, tasks, progress = seed_full_roadmap(supabase_fake, USER_B)

    response = client.post(f"/api/problems/recommend/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 404
    assert response.json() == ROADMAP_NOT_FOUND
    assert recommendation_calls == []
    assert supabase_fake.rows("tasks") == tasks
    assert supabase_fake.rows("progress") == progress


def test_recommend_passes_the_callers_own_roadmap_on(client, supabase_fake, auth_header, recommendation_calls):
    seed_full_roadmap(supabase_fake, USER_B)
    roadmap, _, _ = seed_full_roadmap(supabase_fake, USER_A)

    response = client.post(f"/api/problems/recommend/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"recommendations": RECOMMENDATIONS}
    assert len(recommendation_calls) == 1
    call = recommendation_calls[0]
    assert call["roadmap_id"] == roadmap["id"]
    assert call["roadmap_data"] == ROADMAP_DATA
    assert call["company"] == "Google"
    assert call["user_id"] == USER_A


def test_recommend_on_the_callers_roadmap_still_fails_before_it_writes_anything(client, supabase_fake, auth_header):
    # The route passes no weekly hours to the recommendation tool, which refuses to run
    # without them, so nothing is deleted or inserted.
    roadmap, tasks, progress = seed_full_roadmap(supabase_fake, USER_A)

    response = client.post(f"/api/problems/recommend/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 500
    assert response.json() == {
        "detail": "Error generating recommendations: user_input must contain 'weekly_hours'"
    }
    assert supabase_fake.rows("tasks") == tasks
    assert supabase_fake.rows("progress") == progress


def test_recommend_reports_a_failed_query(client, supabase_fake, auth_header, recommendation_calls):
    roadmap, _, _ = seed_full_roadmap(supabase_fake, USER_A)
    supabase_fake.table_errors["roadmaps"] = DATABASE_ERROR

    response = client.post(f"/api/problems/recommend/{roadmap['id']}", headers=auth_header(USER_A))

    assert response.status_code == 500
    assert response.json() == {"detail": "Error generating recommendations: database unavailable"}
    assert recommendation_calls == []
