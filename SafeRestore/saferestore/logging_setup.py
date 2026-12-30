"""Configures file logging for SafeRestore."""

import logging
from pathlib import Path

LOGGER_NAME = "saferestore"
LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"


def configure_logging(log_path: Path, log_level: str) -> logging.Logger:
    """Send application logs to log_path and return the logger."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(_level_from_name(log_level))
    logger.handlers.clear()
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def _level_from_name(log_level: str) -> int:
    named_level = logging.getLevelName(log_level.upper())
    if isinstance(named_level, int):
        return named_level
    return logging.INFO
