"""Structured logging setup for infra-reader.

Configures a module-level logger with optional file output and colored
console output on Windows via colorama.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

try:
    import colorama

    colorama.init(autoreset=True)
except ImportError:  # pragma: no cover
    pass


class ColoredFormatter(logging.Formatter):
    """Log formatter with ANSI colors by log level."""

    COLORS = {
        "DEBUG": "\033[36m",  # cyan
        "INFO": "\033[32m",  # green
        "WARNING": "\033[33m",  # yellow
        "ERROR": "\033[31m",  # red
        "CRITICAL": "\033[1;31m",  # bold red
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        levelcolor = self.COLORS.get(record.levelname, "")
        record.levelname = f"{levelcolor}{record.levelname}{self.RESET}"
        return super().format(record)


_logger: Optional[logging.Logger] = None


def setup_logging(
    level: str = "INFO",
    log_file: Optional[Path] = None,
    color_output: bool = True,
) -> logging.Logger:
    """Configure and return the package logger.

    Idempotent — calling multiple times reuses the same logger.
    """
    global _logger
    if _logger is not None:
        return _logger

    logger = logging.getLogger("infra_reader")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False

    fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    # Console handler
    console = logging.StreamHandler(sys.stdout)
    if color_output:
        console.setFormatter(ColoredFormatter(fmt=fmt, datefmt=datefmt))
    else:
        console.setFormatter(logging.Formatter(fmt=fmt, datefmt=datefmt))
    logger.addHandler(console)

    # Optional file handler
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter(fmt=fmt, datefmt=datefmt))
        logger.addHandler(file_handler)

    _logger = logger
    return logger


def get_logger() -> logging.Logger:
    """Return the package logger, initializing with defaults if needed."""
    global _logger
    if _logger is None:
        _logger = setup_logging()
    return _logger
