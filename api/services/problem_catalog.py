"""Search the LeetCode problem dataset and read single problems from it.

The API already holds the dataset in memory (`problem_dataset`), so the pages
can ask for the few problems they show instead of downloading the whole file.
`catalog` is built from the shared frame once, when this module is imported,
and is the same for every user: nothing here reads the database.

Problems come in two shapes: a summary, with what a list of problems shows,
and a detail, with every column of the dataset. Topics and companies are
lists, the 0/1 flags are booleans, and a value the dataset leaves empty is
`None` (an empty list for topics and companies).
"""

import copy

import pandas as pd
from pydantic import BaseModel

from services import problem_dataset


class ProblemSummary(BaseModel):
    id: int
    title: str
    difficulty: str
    acceptance_rate: float | None
    related_topics: list[str]
    companies: list[str]
    is_premium: bool
    url: str | None


class ProblemDetail(ProblemSummary):
    description: str | None
    frequency: float | None
    likes: int | None
    dislikes: int | None
    rating: int | None
    discuss_count: int | None
    accepted: str | None
    submissions: str | None
    asked_by_faang: bool
    solution_link: str | None
    similar_questions: str | None


class ProblemPage(BaseModel):
    problems: list[ProblemSummary]
    total: int
    limit: int
    offset: int


class ProblemResponse(BaseModel):
    problem: ProblemDetail


_SUMMARY_FIELDS = tuple(ProblemSummary.model_fields)


def _missing(value) -> bool:
    return value is None or (pd.api.types.is_scalar(value) and pd.isna(value))


def _text(value) -> str | None:
    if _missing(value):
        return None
    # The CSV stores line breaks as CRLF; the pages expect LF.
    return str(value).replace("\r\n", "\n")


def _int(value) -> int | None:
    return None if _missing(value) else int(value)


def _float(value) -> float | None:
    return None if _missing(value) else float(value)


def _flag(value) -> bool:
    return not _missing(value) and bool(int(value))


def _names(value) -> list[str]:
    """A comma-separated cell as a list of names, in the dataset's order."""
    if _missing(value):
        return []
    return [name.strip() for name in str(value).split(",") if name.strip()]


def _detail(row: dict) -> dict:
    return {
        "id": int(row["id"]),
        "title": _text(row.get("title")) or "",
        "difficulty": _text(row.get("difficulty")) or "",
        "acceptance_rate": _float(row.get("acceptance_rate")),
        "related_topics": _names(row.get("related_topics")),
        "companies": _names(row.get("companies")),
        "is_premium": _flag(row.get("is_premium")),
        "url": _text(row.get("url")),
        "description": _text(row.get("description")),
        "frequency": _float(row.get("frequency")),
        "likes": _int(row.get("likes")),
        "dislikes": _int(row.get("dislikes")),
        "rating": _int(row.get("rating")),
        "discuss_count": _int(row.get("discuss_count")),
        "accepted": _text(row.get("accepted")),
        "submissions": _text(row.get("submissions")),
        "asked_by_faang": _flag(row.get("asked_by_faang")),
        "solution_link": _text(row.get("solution_link")),
        "similar_questions": _text(row.get("similar_questions")),
    }


def _summary(detail: dict) -> dict:
    return {field: copy.deepcopy(detail[field]) for field in _SUMMARY_FIELDS}


class ProblemCatalog:
    """The problems of one dataset frame, ready to search."""

    def __init__(self, frame: pd.DataFrame):
        rows = frame.to_dict("records") if not frame.empty else []
        self._details = [_detail(row) for row in rows]
        self._position = {detail["id"]: i for i, detail in enumerate(self._details)}
        # What the filters compare against, folded to lower case once.
        self._titles = [d["title"].casefold() for d in self._details]
        self._descriptions = [(d["description"] or "").casefold() for d in self._details]
        self._difficulties = [d["difficulty"].casefold() for d in self._details]
        self._topics = [frozenset(t.casefold() for t in d["related_topics"]) for d in self._details]
        self._companies = [frozenset(c.casefold() for c in d["companies"]) for d in self._details]

    def __len__(self) -> int:
        return len(self._details)

    def get(self, problem_id: int) -> dict | None:
        """Every field of one problem, or None when the dataset has no such id."""
        position = self._position.get(problem_id)
        return None if position is None else copy.deepcopy(self._details[position])

    def search(
        self,
        *,
        text: str | None = None,
        include_description: bool = False,
        difficulty: str | None = None,
        topic: str | None = None,
        company: str | None = None,
        ids: list[int] | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        """One page of the problems that pass every filter given.

        `text` matches part of the title, or of the description as well when
        `include_description` is set. `difficulty` must equal the problem's;
        `topic` and `company` must equal one of the problem's topics or
        companies. Case is ignored throughout. `ids`
        keeps only those problems, in the order given, once each; ids the
        dataset does not have are skipped. Otherwise problems come in the
        dataset's order (by id). `total` counts every match, not just the page.
        """
        if ids is None:
            positions = range(len(self._details))
        else:
            known = (self._position[i] for i in ids if i in self._position)
            positions = list(dict.fromkeys(known))

        needle = (text or "").strip().casefold()
        wanted_difficulty = (difficulty or "").strip().casefold()
        wanted_topic = (topic or "").strip().casefold()
        wanted_company = (company or "").strip().casefold()

        def matches(position: int) -> bool:
            if needle and needle not in self._titles[position] and not (
                include_description and needle in self._descriptions[position]
            ):
                return False
            if wanted_difficulty and self._difficulties[position] != wanted_difficulty:
                return False
            if wanted_topic and wanted_topic not in self._topics[position]:
                return False
            return not wanted_company or wanted_company in self._companies[position]

        found = [position for position in positions if matches(position)]
        page = found[offset : offset + limit]
        return {
            "problems": [_summary(self._details[position]) for position in page],
            "total": len(found),
            "limit": limit,
            "offset": offset,
        }


catalog = ProblemCatalog(problem_dataset.problems_df)
