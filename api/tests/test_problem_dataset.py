import importlib.util
import logging

import pandas as pd
import pytest

from routers import (
    analytics_router,
    challenge_router,
    interview_router,
    problem_router,
    progress_router,
)
from services import problem_dataset
from tools import ProblemRecommendationTool


def _load_copy(path, name):
    """Run a module's source again as a new module, without registering it."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_routers_share_the_frames_loaded_once():
    assert problem_router.problems_df is problem_dataset.problems_df
    assert analytics_router._problems_df is problem_dataset.problems_by_id
    assert challenge_router._ch_problems_df is problem_dataset.problems_by_id
    assert interview_router._iv_problems_df is problem_dataset.problems_by_id
    assert progress_router._pc_problems_df is problem_dataset.problems_by_id


def test_the_frames_hold_the_same_rows_in_file_order():
    rows, by_id = problem_dataset.problems_df, problem_dataset.problems_by_id

    assert not rows.empty
    assert rows.index.equals(pd.RangeIndex(len(rows)))
    assert by_id.index.is_unique
    assert by_id.index.tolist() == rows["id"].tolist()
    assert by_id.columns.tolist() == rows.columns.tolist()
    assert by_id.loc[1, "title"] == "Two Sum"


def test_the_dataset_loads_whatever_the_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    module = _load_copy(problem_dataset.__file__, "problem_dataset_elsewhere")

    assert module.DATASET_PATH.is_absolute()
    pd.testing.assert_frame_equal(module.problems_df, problem_dataset.problems_df)
    pd.testing.assert_frame_equal(module.problems_by_id, problem_dataset.problems_by_id)


def test_a_dataset_that_cannot_be_read_leaves_empty_frames(monkeypatch, caplog):
    def fail(*args, **kwargs):
        raise FileNotFoundError("no such file")

    monkeypatch.setattr(pd, "read_csv", fail)

    module = _load_copy(problem_dataset.__file__, "problem_dataset_unreadable")

    assert module.problems_df.empty
    assert module.problems_by_id.empty
    [record] = [r for r in caplog.records if r.name == "problem_dataset_unreadable"]
    assert record.levelno == logging.ERROR
    assert record.getMessage() == f"Error loading dataset from {module.DATASET_PATH}"
    assert record.exc_info[0] is FileNotFoundError
    assert str(record.exc_info[1]) == "no such file"


def test_the_api_does_not_start_without_the_dataset(monkeypatch):
    monkeypatch.setattr(problem_dataset, "problems_df", pd.DataFrame())

    with pytest.raises(RuntimeError, match="problem dataset could not be loaded"):
        _load_copy(problem_router.__file__, "problem_router_without_dataset")


def test_the_recommendation_tool_does_not_read_the_file_again(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the dataset was read again")

    monkeypatch.setattr(pd, "read_csv", refuse)

    tool = ProblemRecommendationTool()

    assert tool.df["id"].tolist() == problem_dataset.problems_df["id"].tolist()


def test_the_recommendation_tool_adds_its_column_to_a_copy():
    tool = ProblemRecommendationTool()

    assert tool.df is not problem_dataset.problems_df
    assert "normalized_topics" in tool.df.columns
    assert "normalized_topics" not in problem_dataset.problems_df.columns
