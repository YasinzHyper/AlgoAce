"""The LeetCode problem dataset, loaded once for the whole API.

The routers and the recommendation tool share these frames instead of each
reading the CSV. The path is built from this file's location, so the dataset
loads whatever the working directory is. Nothing may change the frames in
place: copy one before adding a column to it.
"""

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

DATASET_PATH = Path(__file__).resolve().parent.parent / "dataset" / "leetcode-problems.csv"

try:
    # Every column, in the file's row order, with the default index.
    problems_df = pd.read_csv(DATASET_PATH)
    # The same rows indexed by problem id for lookups, keeping `id` as a column.
    problems_by_id = problems_df.set_index("id", drop=False)
except Exception:
    logger.exception("Error loading dataset from %s", DATASET_PATH)
    problems_df = pd.DataFrame()
    problems_by_id = pd.DataFrame()
