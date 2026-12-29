"""The problem explanation route, GET /api/problems/explain.

It takes the signed-in caller like the other problem routes: a request without
the Authorization header is answered 422, and a malformed header or a token
that Supabase rejects 401, before the dataset is read or the crew is built.
The crew is replaced by a fake here, so no model is asked.
"""

import pytest

import agents.crew

EXPLAIN = "/api/problems/explain"
USER = "00000000-0000-4000-8000-00000000000a"
TWO_SUM = 1
MISSING_ID = 999_999

# What the fake crew answers, with what the route makes of it below.
REPLY = {
    "problem_understanding": "### Understanding\nFind the two numbers that add up to the target.",
    "approaches": [
        {
            "approach": "Keep a map from each number seen so far to its index.",
            "time_complexity": "O(n)",
            "space_complexity": "O(n)",
        }
    ],
    "example_walkthrough": "Look up each number's complement before adding the number.",
    "edge_cases": "The same element cannot be used twice.",
    "tips": "- Describe the brute-force idea first.",
}
EXPLANATION = {
    "problem_understanding": "Understanding\nFind the two numbers that add up to the target.",
    "approaches": REPLY["approaches"],
    "example_walkthrough": REPLY["example_walkthrough"],
    "edge_cases": "- The same element cannot be used twice.",
    "tips": REPLY["tips"],
}


@pytest.fixture
def crews(monkeypatch):
    """Replace DSACrew with a fake. The list holds every crew the route builds."""
    built = []

    class FakeCrew:
        def __init__(self):
            self.calls = []
            built.append(self)

        def get_explanation(self, problem_id, problem_details):
            self.calls.append((problem_id, problem_details))
            return REPLY

    monkeypatch.setattr(agents.crew, "DSACrew", FakeCrew)
    return built


@pytest.mark.parametrize("params", [{"problem_id": TWO_SUM}, {"problem_id": MISSING_ID}, {}])
def test_the_route_needs_the_authorization_header(client, crews, params):
    response = client.get(EXPLAIN, params=params)

    assert response.status_code == 422
    assert crews == []


@pytest.mark.parametrize("params", [{"problem_id": TWO_SUM}, {}])
def test_the_route_refuses_a_token_that_supabase_rejects(client, crews, params):
    response = client.get(EXPLAIN, params=params, headers={"Authorization": "Bearer not-a-token"})

    assert response.status_code == 401
    assert crews == []


def test_the_route_refuses_a_header_without_the_bearer_scheme(client, crews, supabase_fake):
    token = supabase_fake.auth.token_for(USER)

    response = client.get(EXPLAIN, params={"problem_id": TWO_SUM}, headers={"Authorization": token})

    assert response.status_code == 401
    assert crews == []


def test_a_signed_in_caller_gets_the_explanation(client, crews, auth_header):
    response = client.get(EXPLAIN, params={"problem_id": TWO_SUM}, headers=auth_header(USER))

    assert response.status_code == 200
    assert response.json() == {"explanation": EXPLANATION}
    (crew,) = crews
    ((problem_id, details),) = crew.calls
    assert problem_id == str(TWO_SUM)
    assert (details["title"], details["difficulty"]) == ("Two Sum", "Easy")


@pytest.mark.parametrize(
    ("params", "status"),
    [({}, 400), ({"problem_id": "two"}, 400), ({"problem_id": MISSING_ID}, 404)],
)
def test_a_signed_in_caller_still_gets_400_and_404(client, crews, auth_header, params, status):
    response = client.get(EXPLAIN, params=params, headers=auth_header(USER))

    assert response.status_code == status
    assert crews == []
