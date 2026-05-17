"""Tests for the tracing helper."""
from __future__ import annotations

import pytest

import tracing


def _clear_langfuse_env(monkeypatch):
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_BASE_URL", raising=False)
    monkeypatch.delenv("LANGFUSE_HOST", raising=False)


def test_should_return_empty_callbacks_when_langfuse_env_vars_missing(monkeypatch):
    _clear_langfuse_env(monkeypatch)

    callbacks = tracing.build_tracing_callbacks()

    assert callbacks == []
    assert tracing.describe_tracing_configuration_issue() is None


def test_should_return_callback_handler_when_langfuse_env_vars_present(monkeypatch):
    _clear_langfuse_env(monkeypatch)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")

    pytest.importorskip("langfuse")
    from langchain_core.callbacks import BaseCallbackHandler

    callbacks = tracing.build_tracing_callbacks()

    assert tracing.describe_tracing_configuration_issue() is None
    assert len(callbacks) == 1
    assert isinstance(callbacks[0], BaseCallbackHandler)


def test_should_disable_tracing_when_base_url_is_missing(monkeypatch):
    _clear_langfuse_env(monkeypatch)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")

    callbacks = tracing.build_tracing_callbacks()

    assert callbacks == []
    assert "LANGFUSE_BASE_URL" in tracing.describe_tracing_configuration_issue()


def test_should_disable_tracing_when_keys_are_inverted(monkeypatch):
    _clear_langfuse_env(monkeypatch)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "sk-lf-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "pk-lf-test")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")

    callbacks = tracing.build_tracing_callbacks()

    assert callbacks == []
    assert tracing.describe_tracing_configuration_issue() == (
        "`LANGFUSE_PUBLIC_KEY` deve começar com `pk-lf-`."
    )


def test_should_explain_legacy_langfuse_host_is_not_supported(monkeypatch):
    _clear_langfuse_env(monkeypatch)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.setenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    callbacks = tracing.build_tracing_callbacks()

    assert callbacks == []
    assert tracing.describe_tracing_configuration_issue() == (
        "Use `LANGFUSE_BASE_URL`; `LANGFUSE_HOST` não é mais reconhecida pelo projeto."
    )


def test_should_not_raise_when_langfuse_init_fails(monkeypatch):
    _clear_langfuse_env(monkeypatch)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")

    def _boom(*args, **kwargs):
        raise RuntimeError("init failed")

    monkeypatch.setattr(tracing, "_load_callback_handler_class", lambda: _boom)

    callbacks = tracing.build_tracing_callbacks()

    assert callbacks == []


def test_should_not_raise_when_langfuse_import_fails(monkeypatch):
    _clear_langfuse_env(monkeypatch)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")

    def _raise_import():
        raise ImportError("no langfuse here")

    monkeypatch.setattr(tracing, "_load_callback_handler_class", _raise_import)

    callbacks = tracing.build_tracing_callbacks()

    assert callbacks == []
