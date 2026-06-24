"""Application logging setup."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

APP_LOGGER_NAME = "screen_recorder"
LOG_FILENAME = "screen-recorder.log"


def default_log_dir() -> Path:
    """Return the platform-friendly directory for persistent app logs."""
    state_home = os.environ.get("XDG_STATE_HOME")
    if state_home:
        return Path(state_home) / "screen-recorder"
    return Path.home() / ".local" / "state" / "screen-recorder"


def default_log_path() -> Path:
    """Return the default log file path."""
    return default_log_dir() / LOG_FILENAME


def configure_logging(log_path: Path | None = None) -> Path:
    """
    Configure root logging for the application.

    Logs are written to a rotating file and mirrored to stderr for development.
    Returns the resolved log path so startup can report it.
    """
    resolved_log_path = log_path or default_log_path()
    resolved_log_path.parent.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s:%(lineno)d: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        resolved_log_path,
        maxBytes=2_000_000,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.DEBUG)
    root.addHandler(file_handler)
    root.addHandler(console_handler)

    logging.captureWarnings(True)
    return resolved_log_path
