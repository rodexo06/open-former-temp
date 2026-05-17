"""Logging configuration for the Normer package.

Idempotent: calling :func:`configure_logging` multiple times does not
duplicate handlers — important under Streamlit, which re-executes the
script aggressively.
"""
from __future__ import annotations

import logging
import sys

_DEFAULT_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_CONFIGURED_FLAG = "_normer_configured"


def configure_logging(level: int = logging.INFO) -> None:
    """Attach a single stdout handler to the root logger.

    Subsequent calls only adjust the level.
    """
    root = logging.getLogger()
    root.setLevel(level)

    if getattr(root, _CONFIGURED_FLAG, False):
        return

    handler = logging.StreamHandler(stream=sys.stdout)
    handler.setFormatter(logging.Formatter(_DEFAULT_FORMAT))
    root.addHandler(handler)
    setattr(root, _CONFIGURED_FLAG, True)


def get_logger(name: str) -> logging.Logger:
    """Return a module-scoped logger."""
    return logging.getLogger(name)
