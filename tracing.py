"""Optional Langfuse tracing for the normer agent pipeline.

Behavior contract:
- If `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and
  `LANGFUSE_BASE_URL` are valid in the environment AND the `langfuse`
  package is importable, return a list with a single LangChain
  `CallbackHandler`.
- Otherwise (missing env vars, invalid env vars, missing package, init
  error) return `[]`.
- Never raise. Failures are silent: the app must run unchanged when
  observability is not configured.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Iterator, List, Optional, Tuple

try:  # pragma: no cover - trivial guard
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - never block import
    pass

_LANGFUSE_PUBLIC_KEY = "LANGFUSE_PUBLIC_KEY"
_LANGFUSE_SECRET_KEY = "LANGFUSE_SECRET_KEY"
_LANGFUSE_BASE_URL = "LANGFUSE_BASE_URL"
_LANGFUSE_HOST = "LANGFUSE_HOST"


def _read_env(name: str) -> str:
    return os.getenv(name, "").strip()


def _looks_like_public_key(value: str) -> bool:
    return value.startswith("pk-lf-")


def _looks_like_secret_key(value: str) -> bool:
    return value.startswith("sk-lf-")


def _resolve_langfuse_config() -> Optional[Tuple[str, str, str]]:
    public_key = _read_env(_LANGFUSE_PUBLIC_KEY)
    secret_key = _read_env(_LANGFUSE_SECRET_KEY)
    base_url = _read_env(_LANGFUSE_BASE_URL)

    if not public_key or not secret_key or not base_url:
        return None
    if not _looks_like_public_key(public_key):
        return None
    if not _looks_like_secret_key(secret_key):
        return None
    return public_key, secret_key, base_url


def describe_tracing_configuration_issue() -> Optional[str]:
    """Describe why Langfuse tracing is disabled, or `None` if config is valid."""
    public_key = _read_env(_LANGFUSE_PUBLIC_KEY)
    secret_key = _read_env(_LANGFUSE_SECRET_KEY)
    base_url = _read_env(_LANGFUSE_BASE_URL)
    legacy_host = _read_env(_LANGFUSE_HOST)

    if not any((public_key, secret_key, base_url, legacy_host)):
        return None
    if legacy_host and not base_url:
        return "Use `LANGFUSE_BASE_URL`; `LANGFUSE_HOST` não é mais reconhecida pelo projeto."
    if not public_key or not secret_key or not base_url:
        return (
            "Defina `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` e "
            "`LANGFUSE_BASE_URL` para habilitar o tracing."
        )
    if not _looks_like_public_key(public_key):
        return "`LANGFUSE_PUBLIC_KEY` deve começar com `pk-lf-`."
    if not _looks_like_secret_key(secret_key):
        return "`LANGFUSE_SECRET_KEY` deve começar com `sk-lf-`."
    return None


def _load_callback_handler_class():
    """Import the Langfuse LangChain CallbackHandler."""
    from langfuse.langchain import CallbackHandler

    return CallbackHandler


def build_tracing_callbacks() -> List[object]:
    """Return LangChain callbacks for Langfuse tracing, or `[]` if disabled."""
    if _resolve_langfuse_config() is None:
        return []

    try:
        handler_cls = _load_callback_handler_class()
        return [handler_cls()]
    except Exception:
        return []


def flush_tracing() -> None:
    """Flush any buffered Langfuse events."""
    if not _langfuse_enabled():
        return
    try:
        from langfuse import get_client

        get_client().flush()
    except Exception:
        pass


def _langfuse_enabled() -> bool:
    return _resolve_langfuse_config() is not None


@contextmanager
def trace_run(
    name: str,
    user_input: Any,
    metadata: Optional[dict] = None,
    tags: Optional[List[str]] = None,
) -> Iterator[Optional[Any]]:
    """Open a Langfuse parent span for one agent invocation."""
    if not _langfuse_enabled():
        yield None
        return

    try:
        from langfuse import get_client

        client = get_client()
        with client.start_as_current_span(
            name=name,
            input=user_input,
            metadata=metadata or {},
        ) as span:
            try:
                span.update_trace(
                    name=name,
                    input=user_input,
                    metadata=metadata or {},
                    tags=tags or [],
                )
            except Exception:
                pass
            yield span
    except Exception:
        yield None


def load_system_prompt(
    name: str,
    fallback: str,
    label: str = "production",
) -> Tuple[str, Optional[Any]]:
    """Fetch the system prompt from Langfuse, falling back to a local default."""
    if not _langfuse_enabled():
        return fallback, None

    try:
        from langfuse import get_client

        client = get_client()
        prompt_obj = client.get_prompt(name, label=label)
        text = prompt_obj.get_langchain_prompt()
        return text, prompt_obj
    except Exception:
        return fallback, None
