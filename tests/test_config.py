from pathlib import Path

import pytest

from normer import config


def test_paths_are_path_objects():
    assert isinstance(config.SOURCE_FILE, Path)
    assert isinstance(config.DICIONARIO_PATH, Path)
    assert isinstance(config.INDEX_DIR, Path)
    assert isinstance(config.INDEX_PATH, Path)
    assert isinstance(config.HASH_PATH, Path)


def test_paths_point_to_data_dir():
    assert config.SOURCE_FILE.parts[0] == "data"
    assert config.DICIONARIO_PATH.parts[0] == "data"
    assert config.INDEX_DIR.parts[0] == "data"


def test_llm_defaults(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("LLM_MODEL_NAME", raising=False)

    assert config.resolve_llm_model_name() == "gpt-5.5"
    assert 0 <= config.LLM_TEMPERATURE <= 1
    assert config.MAX_AGENT_ITERATIONS == 50
    assert config.DEFAULT_SEARCH_DEPTH == 10


def test_resolve_openai_api_key_prefers_manual_override(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENAI_API_KEY", "env-key")

    assert config.resolve_openai_api_key("manual-key") == "manual-key"


def test_resolve_openai_api_key_falls_back_to_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENAI_API_KEY", "env-key")

    assert config.resolve_openai_api_key("") == "env-key"


def test_resolve_openai_api_key_returns_empty_when_unconfigured(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    assert config.resolve_openai_api_key() == ""


def test_resolve_llm_model_name_reads_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LLM_MODEL_NAME", "gpt-5.4-mini")

    assert config.resolve_llm_model_name() == "gpt-5.4-mini"


def test_resolve_llm_model_name_defaults_to_gpt_5_5(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("LLM_MODEL_NAME", raising=False)

    assert config.resolve_llm_model_name() == "gpt-5.5"


def test_resolve_embedding_device_prefers_env_override(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("EMBEDDING_DEVICE", "cpu")

    assert config.resolve_embedding_device() == "cpu"


def test_resolve_embedding_device_uses_cuda_when_available(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("EMBEDDING_DEVICE", raising=False)
    monkeypatch.setattr(config, "_cuda_available", lambda: True)

    assert config.resolve_embedding_device() == "cuda"


def test_resolve_embedding_device_falls_back_to_cpu_without_cuda(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("EMBEDDING_DEVICE", raising=False)
    monkeypatch.setattr(config, "_cuda_available", lambda: False)

    assert config.resolve_embedding_device() == "cpu"


def test_resolve_vectorstore_device_prefers_env_override(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VECTORSTORE_DEVICE", "cpu")

    assert config.resolve_vectorstore_device() == "cpu"


def test_resolve_vectorstore_device_defaults_to_cuda(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VECTORSTORE_DEVICE", raising=False)

    assert config.resolve_vectorstore_device() == "cuda"


def test_resolve_vectorstore_gpu_id_defaults_to_zero(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VECTORSTORE_GPU_ID", raising=False)

    assert config.resolve_vectorstore_gpu_id() == 0


def test_resolve_vectorstore_gpu_id_reads_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VECTORSTORE_GPU_ID", "2")

    assert config.resolve_vectorstore_gpu_id() == 2


def test_explain_openai_error_makes_429_actionable():
    message = config.explain_openai_error(
        RuntimeError("429 Too Many Requests"),
        current_model="gpt-5.5",
        context="um teste",
    )

    assert "429" in message
    assert "gpt-5.5" in message
    assert "gpt-5.4-mini" in message
