"""Logging configuration.

Logs contain operational metadata only (ids, sizes, statuses) — never
document content, file bytes, passwords, or tokens.
"""

import logging
import sys


def configure_logging(level: str = "INFO") -> logging.Logger:
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stdout,
    )
    return logging.getLogger("policylens")
