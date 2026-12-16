"""How the API logs: its own loggers at LOG_LEVEL, libraries left as they were.

The start-up tests import config in a fresh interpreter, because only there is
logging unconfigured, as it is when uvicorn imports the app. Inside pytest the
root logger already has pytest's handlers.
"""

import contextlib
import importlib.util
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

import config
from routers import problem_router
from services import problem_dataset

API_DIR = Path(__file__).resolve().parent.parent

# Logs at three levels from three of the API's loggers and at two from a
# library's, configures a second time, and logs once more.
START_UP = """
import logging

import dotenv

dotenv.load_dotenv = lambda *args, **kwargs: False  # only the environment given

import config

for name in ("routers.example", "services.example", "tools"):
    logging.getLogger(name).debug("debug from %s", name)
    logging.getLogger(name).info("info from %s", name)
    logging.getLogger(name).error("error from %s", name)
logging.getLogger("httpx").info("library info")
logging.getLogger("httpx").warning("library warning")
config.configure_logging(config.LOG_LEVEL)
logging.getLogger("routers.example").info("info after configuring again")
"""

# Imports the app, as uvicorn does, with a dataset that cannot be read.
UNREADABLE_DATASET = """
import dotenv
import pandas

dotenv.load_dotenv = lambda *args, **kwargs: False  # only the environment given


def read_csv(path):
    raise OSError("unreadable dataset")


pandas.read_csv = read_csv

import main
"""

DEBUG_LINES = [
    "DEBUG routers.example: debug from routers.example",
    "DEBUG services.example: debug from services.example",
    "DEBUG tools: debug from tools",
]
INFO_LINES = [
    "INFO routers.example: info from routers.example",
    "INFO services.example: info from services.example",
    "INFO tools: info from tools",
    "INFO routers.example: info after configuring again",
]
ERROR_LINES = [
    "ERROR routers.example: error from routers.example",
    "ERROR services.example: error from services.example",
    "ERROR tools: error from tools",
]


def run(script, log_level=None):
    """Run a script from api/ in a new interpreter, with LOG_LEVEL set or unset."""
    env = {key: value for key, value in os.environ.items() if key != "LOG_LEVEL"}
    if log_level is not None:
        env["LOG_LEVEL"] = log_level
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=API_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def start_up(log_level=None):
    """Run START_UP in a new interpreter; return its output lines and its errors."""
    result = run(START_UP, log_level)
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines(), result.stderr


@pytest.mark.parametrize("log_level", [None, "", "INFO", "info"], ids=["unset", "empty", "INFO", "info"])
def test_the_api_logs_info_and_above_to_standard_output_by_default(log_level):
    lines, _ = start_up(log_level)

    assert sorted(lines) == sorted(INFO_LINES + ERROR_LINES)


@pytest.mark.parametrize(
    ("log_level", "expected"),
    [
        ("debug", DEBUG_LINES + INFO_LINES + ERROR_LINES),
        (" WARNING ", ERROR_LINES),
        ("ERROR", ERROR_LINES),
        ("CRITICAL", []),
    ],
    ids=["debug", "warning", "error", "critical"],
)
def test_log_level_sets_how_much_the_api_logs(log_level, expected):
    lines, _ = start_up(log_level)

    assert sorted(lines) == sorted(expected)


def test_an_unknown_log_level_falls_back_to_info_with_a_warning():
    lines, _ = start_up("LOUD")

    warning = "WARNING config: LOG_LEVEL 'LOUD' is not a log level; using INFO"
    assert lines.count(warning) == 2  # at start-up, and when configured again
    assert sorted(line for line in lines if line != warning) == sorted(INFO_LINES + ERROR_LINES)


def test_libraries_still_log_warnings_only_and_not_through_the_api_output():
    lines, errors = start_up("debug")

    assert not [line for line in lines if "library" in line]
    assert "library info" not in errors
    assert "library warning" in errors  # Python's last-resort output, as before


def test_a_dataset_that_cannot_be_read_is_logged_through_the_api_output():
    # The dataset loads while the app is being imported, so this line has its
    # format and its place only if config was imported before the dataset.
    result = run(UNREADABLE_DATASET)

    assert result.returncode != 0
    lines = result.stdout.splitlines()
    assert lines[0] == f"ERROR services.problem_dataset: Error loading dataset from {problem_dataset.DATASET_PATH}"
    assert lines[-1] == "OSError: unreadable dataset"
    assert "Error loading dataset" not in result.stderr
    assert result.stderr.splitlines()[-1] == "RuntimeError: The problem dataset could not be loaded"


@contextlib.contextmanager
def saved_api_loggers(clear_root):
    """Restore the API's loggers afterwards; with clear_root, run with no root handler, as under uvicorn."""
    root = logging.getLogger()
    saved_root = root.handlers[:]
    saved = {name: (logging.getLogger(name).level, logging.getLogger(name).handlers[:]) for name in config.APP_LOGGERS}
    if clear_root:
        root.handlers.clear()
    try:
        yield
    finally:
        root.handlers[:] = saved_root
        for name, (level, handlers) in saved.items():
            logging.getLogger(name).setLevel(level)
            logging.getLogger(name).handlers[:] = handlers


def test_configuring_again_keeps_one_output_for_the_api_loggers(capsys):
    with saved_api_loggers(clear_root=True):
        config.configure_logging("LOUD")
        config.configure_logging("debug")
        handlers = [logging.getLogger(name).handlers[:] for name in config.APP_LOGGERS]
        logging.getLogger("routers.example").debug("debug after configuring again")

    [output] = handlers[0]
    assert all(h == [output] for h in handlers)
    assert isinstance(output, logging.StreamHandler)
    assert capsys.readouterr().out.splitlines() == [
        "WARNING config: LOG_LEVEL 'LOUD' is not a log level; using INFO",
        "DEBUG routers.example: debug after configuring again",
    ]


def test_the_api_adds_no_output_where_logging_is_already_set_up():
    # pytest's handlers are on the root logger, as any set-up that configures it would put its own.
    assert logging.getLogger().handlers

    with saved_api_loggers(clear_root=False):
        config.configure_logging("DEBUG")
        handlers = [logging.getLogger(name).handlers[:] for name in config.APP_LOGGERS]
        levels = [logging.getLogger(name).level for name in config.APP_LOGGERS]

    assert handlers == [[] for _ in config.APP_LOGGERS]
    assert levels == [logging.DEBUG for _ in config.APP_LOGGERS]


def _is_virtualenv(path):
    # Every virtual environment has a pyvenv.cfg at its top, whatever it is called.
    return (path / "pyvenv.cfg").is_file()


def _module_names():
    skip_dirs = {".venv", "__pycache__", "scripts", "tests"}
    for root, dirs, files in os.walk(API_DIR):
        dirs[:] = [
            d for d in dirs if d not in skip_dirs and not d.startswith(".") and not _is_virtualenv(Path(root) / d)
        ]
        for name in files:
            if name.endswith(".py") and name != "start_server.py":
                relative = (Path(root) / name).relative_to(API_DIR).with_suffix("")
                yield ".".join(relative.parts)


def test_every_module_of_the_api_logs_under_a_configured_name():
    names = list(_module_names())

    assert "routers.health_router" in names
    assert "main" in names
    not_covered = [name for name in names if name.split(".")[0] not in config.APP_LOGGERS]
    assert not_covered == [], "add their top-level names to config.APP_LOGGERS"


def test_the_problem_router_logs_the_dataset_it_starts_with(caplog):
    name = "routers.problem_router_started_again"
    caplog.set_level(logging.INFO, logger=name)
    spec = importlib.util.spec_from_file_location(name, problem_router.__file__)
    spec.loader.exec_module(importlib.util.module_from_spec(spec))

    records = [r for r in caplog.records if r.name == name]
    frame = problem_dataset.problems_df
    assert [r.levelno for r in records] == [logging.INFO] * 5
    assert [r.getMessage() for r in records] == [
        "Dataset loaded successfully",
        f"Dataset shape: {frame.shape}",
        f"Dataset columns: {frame.columns.tolist()}",
        f"First few IDs: {frame['id'].head().tolist()}",
        f"ID column type: {frame['id'].dtype}",
    ]
