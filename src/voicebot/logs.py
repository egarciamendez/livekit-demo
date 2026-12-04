"""All logging, LiveKit's stdlib logging included, through loguru as JSON lines."""

import logging
from pathlib import Path

from loguru import logger

# Attributes every stdlib LogRecord has; anything else on a record is an `extra` field LiveKit attached
_RECORD_ATTRS = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}


class InterceptHandler(logging.Handler):
    """Route stdlib logging (which LiveKit uses) into loguru; loguru's documented recipe, plus LiveKit's extras."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        extra = {k: v for k, v in vars(record).items() if k not in _RECORD_ATTRS}
        logger.bind(logger_name=record.name, **extra).opt(exception=record.exc_info).log(level, record.getMessage())


def log_to_file(path: Path) -> None:
    """Send all logging, LiveKit's included, as JSON lines to `path`, fresh for each process."""
    root = logging.getLogger()
    if any(isinstance(h, InterceptHandler) for h in root.handlers):
        return
    logger.remove()  # drop loguru's default stderr sink; LiveKit already prints to the console
    logger.add(path, serialize=True, mode="w", level="DEBUG", encoding="utf-8")
    root.addHandler(InterceptHandler())
