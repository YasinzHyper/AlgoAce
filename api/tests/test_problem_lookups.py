"""What the problem lookups return for real rows of the dataset.

These pin the routers' lookups and the recommendation tool against
dataset/leetcode-problems.csv, so that a change in how the dataset is loaded
cannot change what they return.
"""

import pytest

from routers import (
    analytics_router,
    challenge_router,
    interview_router,
    progress_router,
)
from tools import ProblemRecommendationTool

# Problems in dataset/leetcode-problems.csv used below:
# 1 Two Sum (Easy; Array, Hash Table; 20 companies; 46.7%)
# 4 Median of Two Sorted Arrays (Hard; Array, Binary Search, Divide and Conquer; 12 companies; 31.4%)
# 98 Validate Binary Search Tree (Medium; no topics, no companies; 28.9%)
# 175 Combine Two Tables (Easy; no topics; Adobe, Apple; 64.7%)
TWO_SUM, MEDIAN, VALIDATE_BST, COMBINE_TABLES = 1, 4, 98, 175
NOT_IN_DATASET = 999_999

TWO_SUM_COMPANIES = [
    "Amazon", "Google", "Apple", "Adobe", "Microsoft", "Bloomberg", "Facebook", "Oracle", "Uber", "Expedia",
    "Twitter", "Nagarro", "SAP", "Yahoo", "Cisco", "Qualcomm", "tcs", "Goldman Sachs", "Yandex", "ServiceNow",
]
MEDIAN_COMPANIES = [
    "Amazon", "Goldman Sachs", "Facebook", "Microsoft", "Apple", "Adobe", "Google", "Bloomberg", "Zillow",
    "Uber", "Flipkart", "Paypal",
]


# analytics_router._lookup_problem


@pytest.mark.parametrize(
    ("problem_id", "expected"),
    [
        (TWO_SUM, {"title": "Two Sum", "difficulty": "Easy", "related_topics": ["Array", "Hash Table"]}),
        (
            MEDIAN,
            {
                "title": "Median of Two Sorted Arrays",
                "difficulty": "Hard",
                "related_topics": ["Array", "Binary Search", "Divide and Conquer"],
            },
        ),
        (VALIDATE_BST, {"title": "Validate Binary Search Tree", "difficulty": "Medium", "related_topics": []}),
        (NOT_IN_DATASET, {"title": "Problem #999999", "difficulty": "Unknown", "related_topics": []}),
    ],
)
def test_analytics_lookup(problem_id, expected):
    assert analytics_router._lookup_problem(problem_id) == expected


# challenge_router._problem_detail


def test_challenge_detail_of_a_problem_with_topics_and_companies():
    assert challenge_router._problem_detail(TWO_SUM) == {
        "id": 1,
        "title": "Two Sum",
        "difficulty": "Easy",
        "related_topics": ["Array", "Hash Table"],
        "companies": TWO_SUM_COMPANIES,
        "acceptance_rate": 46.7,
    }


def test_challenge_detail_of_a_problem_without_topics_or_companies():
    detail = challenge_router._problem_detail(VALIDATE_BST)

    assert detail == {
        "id": 98,
        "title": "Validate Binary Search Tree",
        "difficulty": "Medium",
        "related_topics": [],
        "companies": [],
        "acceptance_rate": 28.9,
    }
    assert type(detail["id"]) is int


def test_challenge_detail_of_a_problem_with_companies_but_no_topics():
    detail = challenge_router._problem_detail(COMBINE_TABLES)

    assert detail["related_topics"] == []
    assert detail["companies"] == ["Adobe", "Apple"]
    assert detail["acceptance_rate"] == 64.7


def test_challenge_detail_is_none_for_a_problem_not_in_the_dataset():
    assert challenge_router._problem_detail(NOT_IN_DATASET) is None


# interview_router._problem_detail


def test_interview_detail_without_the_description():
    assert interview_router._problem_detail(MEDIAN) == {
        "id": 4,
        "title": "Median of Two Sorted Arrays",
        "difficulty": "Hard",
        "related_topics": ["Array", "Binary Search", "Divide and Conquer"],
    }


def test_interview_detail_with_the_description():
    detail = interview_router._problem_detail(TWO_SUM, include_description=True)

    assert set(detail) == {"id", "title", "difficulty", "related_topics", "description"}
    assert detail["related_topics"] == ["Array", "Hash Table"]
    assert detail["description"].startswith("Given an array of integers `nums` and an integer `target`")
    # The whole description. Counted with LF line ends: a Windows checkout may
    # turn the CSV's line ends into CRLF.
    assert len(detail["description"].replace("\r\n", "\n")) == 637


def test_interview_detail_of_a_problem_without_topics():
    detail = interview_router._problem_detail(COMBINE_TABLES, include_description=True)

    assert detail["related_topics"] == []
    assert detail["description"] == "SQL Schema"


def test_interview_detail_is_none_for_a_problem_not_in_the_dataset():
    assert interview_router._problem_detail(NOT_IN_DATASET) is None
    assert interview_router._problem_detail(NOT_IN_DATASET, include_description=True) is None


# progress_router._primary_topic_for and _problem_meta


@pytest.mark.parametrize(
    ("problem_id", "expected"),
    [(TWO_SUM, "Array"), (MEDIAN, "Array"), (VALIDATE_BST, "General"), (NOT_IN_DATASET, "General")],
)
def test_progress_primary_topic(problem_id, expected):
    assert progress_router._primary_topic_for(problem_id) == expected


@pytest.mark.parametrize(
    ("problem_id", "expected"),
    [
        (TWO_SUM, {"id": 1, "title": "Two Sum", "difficulty": "Easy", "topics": ["Array", "Hash Table"]}),
        (COMBINE_TABLES, {"id": 175, "title": "Combine Two Tables", "difficulty": "Easy", "topics": []}),
        (NOT_IN_DATASET, {"id": 999_999, "title": "Problem #999999", "difficulty": "Unknown", "topics": []}),
    ],
)
def test_progress_problem_meta(problem_id, expected):
    assert progress_router._problem_meta(problem_id) == expected


# tools.ProblemRecommendationTool

ROADMAP_WEEKS = [
    {"week": 1, "DSA": {"Arrays": "Basic", "Hash Table": "Intermediate"}, "Other": {"OOP": "Basic"}},
    {"week": 2, "DSA": {"Binary Search": "Advanced"}},
    {"week": 3, "DSA": {}},
    {"week": 4, "DSA": {"Graph": "Expert"}},
]


def test_recommendations_without_a_company():
    weeks = ProblemRecommendationTool()._run(
        roadmap_data=ROADMAP_WEEKS, company=None, user_input={"weekly_hours": 4}
    )

    # Weeks 3 and 4 have no topic with a known level, so they are left out.
    assert weeks == [
        {"week": 1, "problems": [1, 26, 27, 35, 53, 66, 3, 18, 36], "other_topics": ["OOP"]},
        {"week": 2, "problems": [4, 154, 174, 302], "other_topics": []},
    ]
    assert all(type(problem_id) is int for week in weeks for problem_id in week["problems"])


def test_recommendations_put_the_preferred_companies_first():
    weeks = ProblemRecommendationTool()._run(
        roadmap_data=ROADMAP_WEEKS, company="Google, Uber", user_input={"weekly_hours": 4}
    )

    assert weeks == [
        {"week": 1, "problems": [1, 1184, 914, 830, 1064, 747, 3, 447, 648], "other_topics": ["OOP"]},
        {"week": 2, "problems": [4, 483, 1231, 1157], "other_topics": []},
    ]
