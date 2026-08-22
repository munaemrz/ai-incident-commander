"""Structured logging setup.

Every log line is JSON with a fixed set of correlation fields
(`request_id`, `incident_id`, `investigation_id`, `tool_call_id`) bound via
contextvars, so a single incident's activity can be grepped/filtered in any
log aggregator without parsing free-text messages. Chain-of-thought / raw LLM
prompts are never logged — see aic.agents for what agent activity logging
does emit (concise structured summaries only).
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog


def configure_logging(log_level: str = "INFO") -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=log_level)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelNamesMapping()[log_level]
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> Any:
    # structlog's return type genuinely depends on `wrapper_class` in
    # configure_logging above; `Any` here is honest, not a shortcut.
    return structlog.get_logger(name)
