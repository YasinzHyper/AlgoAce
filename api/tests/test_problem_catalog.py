"""The problem catalog: GET /api/problems/catalog and /api/problems/catalog/{problem_id}.

Both routes serve the dataset the API holds in memory to a signed-in caller,
and read no table. The expected results are worked out from the dataset frame
with pandas, independently of the catalog's own code.
"""

import numpy as np
import pandas as pd
import pytest

from services import problem_catalog, problem_dataset
from services.problem_catalog import ProblemCatalog, ProblemDetail, ProblemSummary

USER = "00000000-0000-4000-8000-00000000000a"
SEARCH = "/api/problems/catalog"
SUMMARY_KEYS = set(ProblemSummary.model_fields)
DETAIL_KEYS = set(ProblemDetail.model_fields)

FRAME = problem_dataset.problems_df


def names(cell):
    return [] if pd.isna(cell) else [name.strip() for name in cell.split(",")]


def ids_where(mask):
    return FRAME.loc[mask, "id"].tolist()


def has_name(column, name):
    return FRAME[column].map(lambda cell: name.lower() in [n.lower() for n in names(cell)])


def search(client, auth_header, **params):
    response = client.get(SEARCH, params=params, headers=auth_header(USER))
    assert response.status_code == 200, response.text
    return response.json()


def returned_ids(body):
    return [problem["id"] for problem in body["problems"]]


# Signed-in callers only


@pytest.mark.parametrize("path", [SEARCH, f"{SEARCH}/1"])
def test_the_catalog_needs_the_authorization_header(client, path):
    response = client.get(path)

    assert response.status_code == 422


@pytest.mark.parametrize("path", [SEARCH, f"{SEARCH}/1"])
def test_the_catalog_refuses_a_token_that_supabase_rejects(client, path):
    response = client.get(path, headers={"Authorization": "Bearer not-a-token"})

    assert response.status_code == 401


def test_the_catalog_reads_no_table(client, supabase_fake, auth_header, monkeypatch):
    def no_table(name):
        pytest.fail(f"the catalog read the {name} table")

    monkeypatch.setattr(supabase_fake, "table", no_table)

    assert client.get(SEARCH, params={"q": "sum"}, headers=auth_header(USER)).status_code == 200
    assert client.get(f"{SEARCH}/1", headers=auth_header(USER)).status_code == 200
    assert supabase_fake.rpc_calls == []


# GET /api/problems/catalog


def test_without_filters_the_first_page_comes_in_id_order(client, auth_header):
    body = search(client, auth_header)

    assert returned_ids(body) == FRAME["id"].tolist()[:20]
    assert body["total"] == len(FRAME)
    assert (body["limit"], body["offset"]) == (20, 0)


def test_a_result_is_a_summary_of_the_problem(client, auth_header):
    body = search(client, auth_header, ids=20)

    assert body["problems"] == [
        {
            "id": 20,
            "title": "Valid Parentheses",
            "difficulty": "Easy",
            "acceptance_rate": FRAME.loc[19, "acceptance_rate"],
            "related_topics": ["String", "Stack"],
            "companies": names(FRAME.loc[19, "companies"]),
            "is_premium": False,
            "url": "https://leetcode.com/problems/valid-parentheses",
        }
    ]


def test_a_problem_without_companies_or_topics_has_empty_lists(client, auth_header):
    bare = ids_where(FRAME["companies"].isna() & FRAME["related_topics"].isna())[0]

    (problem,) = search(client, auth_header, ids=bare)["problems"]

    assert problem["companies"] == []
    assert problem["related_topics"] == []


def test_text_matches_part_of_the_title_whatever_the_case(client, auth_header):
    expected = ids_where(FRAME["title"].str.lower().str.contains("two sum", regex=False))

    body = search(client, auth_header, q="  TWO sum ")

    assert returned_ids(body) == expected
    assert body["total"] == len(expected) > 1
    assert 1 in expected


def test_text_matches_descriptions_only_when_asked(client, auth_header):
    phrase = "indices of the two numbers"
    in_titles = ids_where(FRAME["title"].str.lower().str.contains(phrase, regex=False))
    in_either = ids_where(
        FRAME["title"].str.lower().str.contains(phrase, regex=False)
        | FRAME["description"].str.lower().str.contains(phrase, regex=False)
    )

    assert search(client, auth_header, q=phrase)["total"] == len(in_titles) == 0
    body = search(client, auth_header, q=phrase, include_description="true", limit=100)
    assert returned_ids(body) == in_either
    assert 1 in in_either


def test_a_difficulty_keeps_only_that_difficulty(client, auth_header):
    expected = ids_where(FRAME["difficulty"] == "Hard")

    body = search(client, auth_header, difficulty="hard", limit=100)

    assert body["total"] == len(expected)
    assert returned_ids(body) == expected[:100]
    assert {problem["difficulty"] for problem in body["problems"]} == {"Hard"}


@pytest.mark.parametrize("value", ["Hard", "expert", ""])
def test_a_difficulty_must_be_easy_medium_or_hard(client, auth_header, value):
    response = client.get(SEARCH, params={"difficulty": value}, headers=auth_header(USER))

    assert response.status_code == 422


def test_a_topic_must_equal_one_of_the_problems_topics(client, auth_header):
    expected = ids_where(has_name("related_topics", "Hash Table"))

    body = search(client, auth_header, topic="hash table", limit=100)

    assert body["total"] == len(expected) > 100
    assert returned_ids(body) == expected[:100]
    assert all("Hash Table" in problem["related_topics"] for problem in body["problems"])
    assert search(client, auth_header, topic="hash")["total"] == 0


def test_a_company_must_equal_one_of_the_problems_companies(client, auth_header):
    expected = ids_where(has_name("companies", "Google"))

    body = search(client, auth_header, company="GOOGLE", limit=100)

    assert body["total"] == len(expected) > 100
    assert returned_ids(body) == expected[:100]
    assert search(client, auth_header, company="Goog")["total"] == 0


def test_every_filter_given_must_pass(client, auth_header):
    expected = ids_where(
        FRAME["title"].str.lower().str.contains("sum", regex=False)
        & (FRAME["difficulty"] == "Medium")
        & has_name("related_topics", "Array")
        & has_name("companies", "Amazon")
    )

    body = search(
        client, auth_header, q="sum", difficulty="medium", topic="array", company="amazon", limit=100
    )

    assert returned_ids(body) == expected
    assert body["total"] == len(expected) > 1


def test_ids_keep_those_problems_in_the_order_given(client, auth_header):
    body = search(client, auth_header, ids=[20, 1, 121, 1, 999_999])

    assert returned_ids(body) == [20, 1, 121]
    assert body["total"] == 3


def test_ids_are_filtered_like_any_other_problems(client, auth_header):
    wanted = [4, 2, 1, 23]
    by_id = problem_dataset.problems_by_id
    expected = [i for i in wanted if by_id.loc[i, "difficulty"] == "Hard"]

    body = search(client, auth_header, ids=wanted, difficulty="hard")

    assert returned_ids(body) == expected
    assert 0 < len(expected) < len(wanted)


def test_ids_that_the_dataset_does_not_have_find_nothing(client, auth_header):
    body = search(client, auth_header, ids=[999_999, 0, -1])

    assert body == {"problems": [], "total": 0, "limit": 20, "offset": 0}


def test_a_search_that_matches_nothing_is_an_empty_page(client, auth_header):
    body = search(client, auth_header, q="no problem is called this")

    assert body == {"problems": [], "total": 0, "limit": 20, "offset": 0}


def test_limit_and_offset_choose_the_page(client, auth_header):
    hard = ids_where(FRAME["difficulty"] == "Hard")

    body = search(client, auth_header, difficulty="hard", limit=7, offset=10)

    assert returned_ids(body) == hard[10:17]
    assert body["total"] == len(hard)
    assert (body["limit"], body["offset"]) == (7, 10)


def test_an_offset_past_the_last_match_is_an_empty_page(client, auth_header):
    body = search(client, auth_header, offset=len(FRAME))

    assert body["problems"] == []
    assert body["total"] == len(FRAME)


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"q": "x" * 101},
        {"topic": "x" * 61},
        {"company": "x" * 61},
        {"ids": list(range(1, 102))},
        {"ids": "abc"},
    ],
)
def test_parameters_out_of_bounds_are_refused(client, auth_header, params):
    response = client.get(SEARCH, params=params, headers=auth_header(USER))

    assert response.status_code == 422


def test_the_bounds_themselves_are_accepted(client, auth_header):
    body = search(client, auth_header, limit=100, q="x" * 100, ids=list(range(1, 101)))

    assert body["limit"] == 100


# GET /api/problems/catalog/{problem_id}


def test_one_problem_has_every_field_of_the_dataset(client, auth_header):
    response = client.get(f"{SEARCH}/1", headers=auth_header(USER))

    assert response.status_code == 200
    problem = response.json()["problem"]
    assert set(problem) == DETAIL_KEYS
    assert problem["id"] == 1
    assert problem["title"] == "Two Sum"
    assert problem["related_topics"] == ["Array", "Hash Table"]
    assert problem["description"] == FRAME.loc[0, "description"].replace("\r\n", "\n")
    assert "\r" not in problem["description"]
    assert problem["asked_by_faang"] is True
    assert problem["likes"] == FRAME.loc[0, "likes"]


def test_a_problem_the_dataset_does_not_have_is_404(client, auth_header):
    response = client.get(f"{SEARCH}/999999", headers=auth_header(USER))

    assert response.status_code == 404
    assert response.json() == {"detail": "Problem not found"}


def test_a_problem_id_must_be_a_number(client, auth_header):
    response = client.get(f"{SEARCH}/two-sum", headers=auth_header(USER))

    assert response.status_code == 422


# The catalog itself


def test_every_problem_in_the_dataset_fits_both_shapes():
    catalog = problem_catalog.catalog

    assert len(catalog) == len(FRAME)
    for problem_id in FRAME["id"]:
        detail = catalog.get(int(problem_id))
        ProblemDetail.model_validate(detail)
        ProblemSummary.model_validate({key: detail[key] for key in SUMMARY_KEYS})


def test_empty_cells_become_none_empty_lists_and_false():
    frame = pd.DataFrame(
        {
            "id": [7],
            "title": ["Example"],
            "description": ["First line\r\nSecond line"],
            "is_premium": [np.nan],
            "difficulty": ["Medium"],
            "solution_link": [np.nan],
            "acceptance_rate": [np.nan],
            "frequency": [np.nan],
            "url": [np.nan],
            "discuss_count": [np.nan],
            "accepted": [np.nan],
            "submissions": [np.nan],
            "companies": [" Amazon ,  , Google"],
            "related_topics": [np.nan],
            "likes": [np.nan],
            "dislikes": [np.nan],
            "rating": [np.nan],
            "asked_by_faang": [1],
            "similar_questions": [np.nan],
        }
    )

    detail = ProblemCatalog(frame).get(7)

    assert detail == {
        "id": 7,
        "title": "Example",
        "difficulty": "Medium",
        "acceptance_rate": None,
        "related_topics": [],
        "companies": ["Amazon", "Google"],
        "is_premium": False,
        "url": None,
        "description": "First line\nSecond line",
        "frequency": None,
        "likes": None,
        "dislikes": None,
        "rating": None,
        "discuss_count": None,
        "accepted": None,
        "submissions": None,
        "asked_by_faang": True,
        "solution_link": None,
        "similar_questions": None,
    }


def test_a_catalog_of_an_empty_frame_is_empty():
    catalog = ProblemCatalog(pd.DataFrame())

    assert len(catalog) == 0
    assert catalog.get(1) is None
    assert catalog.search(text="sum") == {"problems": [], "total": 0, "limit": 20, "offset": 0}


def test_changing_a_returned_problem_leaves_the_catalog_alone():
    catalog = problem_catalog.catalog

    catalog.get(1)["title"] = "Changed"
    catalog.search(ids=[1])["problems"][0]["related_topics"].append("Changed")

    assert catalog.get(1)["title"] == "Two Sum"
    assert catalog.search(ids=[1])["problems"][0]["related_topics"] == ["Array", "Hash Table"]


def test_building_a_catalog_leaves_the_shared_frame_as_it_was():
    before = FRAME.copy()

    ProblemCatalog(FRAME)

    pd.testing.assert_frame_equal(FRAME, before)
