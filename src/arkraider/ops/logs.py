"""structlog setup (REQ-149).

One JSON object per line in the container (collected by Docker, later Loki - REQ-162);
coloured, readable lines when a person watches a terminal.
"""

from __future__ import annotations

import logging
import sys
from typing import Any, Literal, TextIO

import structlog
from structlog.tracebacks import ExceptionDictTransformer
from structlog.typing import FilteringBoundLogger, Processor

LogFormat = Literal["auto", "json", "console"]


def configure_logging(log_format: LogFormat = "auto", *, stream: TextIO | None = None) -> None:
    """Configure structlog once at startup. `auto` means JSON unless stdout is a TTY."""
    stream = stream or sys.stdout
    use_json = log_format == "json" or (log_format == "auto" and not stream.isatty())
    processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    # Tracebacks without local variables: locals can hold secrets (bot token, ping URL).
    if use_json:
        processors += [
            structlog.processors.ExceptionRenderer(ExceptionDictTransformer(show_locals=False)),
            structlog.processors.JSONRenderer(),
        ]
    else:
        processors.append(
            structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback)
        )
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        logger_factory=structlog.PrintLoggerFactory(stream),
        cache_logger_on_first_use=False,
    )


def get_logger(**context: Any) -> FilteringBoundLogger:
    logger: FilteringBoundLogger = structlog.get_logger("arkraider", **context)
    return logger
