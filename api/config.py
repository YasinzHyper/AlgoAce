import logging
import os
import sys

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Load environment variables from .env file
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("MODEL")
# How much the API logs: DEBUG, INFO, WARNING, ERROR or CRITICAL.
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Validate required environment variables
def validate_env():
    if not SUPABASE_URL:
        raise ValueError("SUPABASE_URL environment variable is not set") 
    if not SUPABASE_KEY:
        raise ValueError("SUPABASE_KEY environment variable is not set") 
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY environment variable is not set")
    if not MODEL:
        raise ValueError("MODEL environment variable is not set")

# The top-level names of the API's own modules and packages. A module logs
# through logging.getLogger(__name__), a logger under one of these names.
APP_LOGGERS = ("agents", "config", "main", "models", "routers", "services", "supabase_client", "tools")
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
_LOG_HANDLER_NAME = "algoace"


def configure_logging(level_name):
    """Set the level of the API's own loggers, and give them an output.

    Only the API's loggers change. The root logger is left alone, so libraries
    still log warnings and errors only, as before (at INFO, httpx would log the
    address of every Supabase request). The output, standard output, where
    print() used to write, is added once, and only when nothing else has
    configured logging: under pytest, the API's records go to pytest instead.
    An unknown level falls back to INFO with a warning, so a typo in LOG_LEVEL
    does not stop the API from starting.
    """
    level = (level_name or "INFO").strip().upper()
    unknown = level not in LOG_LEVELS
    if unknown:
        level = "INFO"

    handler = None
    if not logging.getLogger().handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.set_name(_LOG_HANDLER_NAME)
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))

    for name in APP_LOGGERS:
        app_logger = logging.getLogger(name)
        app_logger.setLevel(level)
        if handler and not any(h.get_name() == _LOG_HANDLER_NAME for h in app_logger.handlers):
            app_logger.addHandler(handler)

    if unknown:
        logger.warning("LOG_LEVEL %r is not a log level; using INFO", level_name)


# Set once, at start-up. The app imports config before any of its modules logs.
configure_logging(LOG_LEVEL)
