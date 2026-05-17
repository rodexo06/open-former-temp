"""Constantes e caminhos centralizados do projeto Normer.

Mantém em um único lugar tudo que antes estava hard-coded em ``app.py``:
caminhos para a base normativa, dicionário de dados, índice FAISS persistido
e parâmetros default do LLM/agente.
"""
from __future__ import annotations

import os
from pathlib import Path

try:  # pragma: no cover - trivial guard
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - never block import
    pass

DATA_DIR: Path = Path("data")

SOURCE_FILE: Path = DATA_DIR / "norma_bacen.txt"
DICIONARIO_PATH: Path = DATA_DIR / "dicionario_dados.json"

INDEX_DIR: Path = DATA_DIR / "faiss_index"
INDEX_PATH: Path = INDEX_DIR / "index"
HASH_PATH: Path = INDEX_DIR / "source_hash.txt"

EMBEDDING_MODEL_NAME: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

def _cuda_available() -> bool:
    try:
        import torch
    except Exception:
        return False
    return bool(torch.cuda.is_available())


def resolve_embedding_device() -> str:
    """Resolve o dispositivo dos embeddings com preferência por GPU."""
    configured = os.getenv("EMBEDDING_DEVICE", "").strip().lower()
    if configured:
        return configured
    return "cuda" if _cuda_available() else "cpu"


EMBEDDING_DEVICE: str = resolve_embedding_device()


def resolve_vectorstore_device() -> str:
    """Resolve o dispositivo do índice vetorial."""
    configured = os.getenv("VECTORSTORE_DEVICE", "").strip().lower()
    if configured:
        return configured
    return "cuda"


def resolve_vectorstore_gpu_id() -> int:
    """Resolve o id da GPU usada pelo índice vetorial."""
    configured = os.getenv("VECTORSTORE_GPU_ID", "").strip()
    if not configured:
        return 0
    return int(configured)


VECTORSTORE_DEVICE: str = resolve_vectorstore_device()
VECTORSTORE_GPU_ID: int = resolve_vectorstore_gpu_id()

def resolve_llm_model_name() -> str:
    """Resolve o modelo OpenAI priorizando override por ambiente."""
    configured = os.getenv("LLM_MODEL_NAME", "").strip()
    if configured:
        return configured
    return "gpt-5.5"


LLM_MODEL_NAME: str = resolve_llm_model_name()
LLM_TEMPERATURE: float = 1.0

DEFAULT_SEARCH_DEPTH: int = 10
MAX_AGENT_ITERATIONS: int = 50


def resolve_openai_api_key(override: str | None = None) -> str:
    """Resolve a chave da OpenAI priorizando a sobrescrita manual da UI."""
    manual_value = (override or "").strip()
    if manual_value:
        return manual_value
    return os.getenv("OPENAI_API_KEY", "").strip()


def explain_openai_error(exc: Exception, *, current_model: str, context: str) -> str:
    """Normaliza erros comuns da OpenAI para mensagens mais acionáveis."""
    message = str(exc).strip() or exc.__class__.__name__
    lower = message.lower()

    if "429" in lower or "rate limit" in lower or "too many requests" in lower:
        return (
            f"OpenAI retornou 429 durante {context}. "
            "A chamada chegou à API, mas foi rejeitada por limite/quota/permissão do modelo. "
            f"Modelo atual: {current_model}. "
            "Verifique billing/quota do projeto e, se necessário, teste um modelo menor via "
            "`LLM_MODEL_NAME` no `.env` (ex.: `gpt-5.4-mini`). "
            f"Erro original: {message}"
        )

    return message
