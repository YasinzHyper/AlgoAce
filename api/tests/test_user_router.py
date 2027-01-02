"""The profile routes, GET /api/user/ and POST /api/user/update.

They take the signed-in caller like the other routers: from the
`Authorization: Bearer <token>` header, and from nothing else. A request
without the header is answered 422, a token in the query string included, and
a malformed header or a token that Supabase rejects 401, before the users
table is read or written.
"""

import pytest

USER_A = "00000000-0000-4000-8000-00000000000a"
USER_B = "00000000-0000-4000-8000-00000000000b"

GET_USER = "/api/user/"
UPDATE_USER = "/api/user/update"

ROW_A = {"id": USER_A, "goal": "Backend interviews", "deadline": "2027-03-01", "weekly_hours": 10}
ROW_B = {"id": USER_B, "goal": "Frontend interviews", "deadline": "2027-04-01", "weekly_hours": 5}
UPDATE = {"deadline": "2027-05-01", "goal": "System design", "weekly_hours": 12}


@pytest.fixture
def users(supabase_fake):
    supabase_fake.seed("users", [ROW_A, ROW_B])
    return supabase_fake


# --- Refused: no header, a token in the query string, a bad header


def test_get_needs_the_authorization_header(client, users):
    response = client.get(GET_USER)

    assert response.status_code == 422


def test_get_refuses_a_token_in_the_query_string(client, users):
    token = users.auth.token_for(USER_A)

    response = client.get(GET_USER, params={"token": token})

    assert response.status_code == 422


def test_get_refuses_a_token_that_supabase_rejects(client, users):
    response = client.get(GET_USER, headers={"Authorization": "Bearer not-a-token"})

    assert response.status_code == 401
    assert "invalid JWT" in response.json()["detail"]


def test_get_refuses_a_header_without_the_bearer_scheme(client, users):
    token = users.auth.token_for(USER_A)

    response = client.get(GET_USER, headers={"Authorization": token})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid authorization header"}


def test_update_needs_the_authorization_header(client, users):
    response = client.post(UPDATE_USER, json=UPDATE)

    assert response.status_code == 422
    assert users.rows("users") == [ROW_A, ROW_B]


def test_update_refuses_a_token_in_the_query_string(client, users):
    token = users.auth.token_for(USER_A)

    response = client.post(UPDATE_USER, params={"token": token}, json=UPDATE)

    assert response.status_code == 422
    assert users.rows("users") == [ROW_A, ROW_B]


def test_update_refuses_a_token_that_supabase_rejects(client, users):
    response = client.post(UPDATE_USER, json=UPDATE, headers={"Authorization": "Bearer not-a-token"})

    assert response.status_code == 401
    assert "invalid JWT" in response.json()["detail"]
    assert users.rows("users") == [ROW_A, ROW_B]


def test_update_refuses_a_header_without_the_bearer_scheme(client, users):
    token = users.auth.token_for(USER_A)

    response = client.post(UPDATE_USER, json=UPDATE, headers={"Authorization": token})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid authorization header"}
    assert users.rows("users") == [ROW_A, ROW_B]


# --- Accepted: a valid token in the header reaches the caller's row only


def test_get_returns_the_callers_row(client, users, auth_header):
    response = client.get(GET_USER, headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == ROW_A


def test_update_changes_the_callers_row_only(client, users, auth_header):
    response = client.post(UPDATE_USER, json=UPDATE, headers=auth_header(USER_A))

    assert response.status_code == 200
    assert response.json() == {"message": "User data updated successfully"}
    assert users.rows("users") == [{**ROW_A, **UPDATE}, ROW_B]
