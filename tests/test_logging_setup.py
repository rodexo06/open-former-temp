import logging

from normer.logging_setup import configure_logging, get_logger


def test_configure_logging_is_idempotent():
    configure_logging()
    initial = len(logging.getLogger().handlers)
    configure_logging()
    configure_logging()
    assert len(logging.getLogger().handlers) == initial


def test_get_logger_returns_module_logger():
    logger = get_logger("normer.test")
    assert isinstance(logger, logging.Logger)
    assert logger.name == "normer.test"
