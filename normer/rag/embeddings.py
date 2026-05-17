"""HuggingFace embeddings factory."""
from __future__ import annotations

from langchain_huggingface import HuggingFaceEmbeddings

from normer.config import EMBEDDING_DEVICE, EMBEDDING_MODEL_NAME
from normer.logging_setup import get_logger

logger = get_logger(__name__)


def build_embeddings() -> HuggingFaceEmbeddings:
    """Carrega o modelo de embeddings preferindo GPU quando disponível."""
    logger.info("Carregando modelo de embeddings %s no dispositivo %s",
                EMBEDDING_MODEL_NAME, EMBEDDING_DEVICE)
    try:
        embeddings = HuggingFaceEmbeddings(
            model_name=EMBEDDING_MODEL_NAME,
            model_kwargs={"device": EMBEDDING_DEVICE},
        )
    except Exception:
        if EMBEDDING_DEVICE != "cpu":
            logger.exception(
                "Falha ao carregar embeddings em %s; tentando fallback para CPU",
                EMBEDDING_DEVICE,
            )
            embeddings = HuggingFaceEmbeddings(
                model_name=EMBEDDING_MODEL_NAME,
                model_kwargs={"device": "cpu"},
            )
            logger.info("Modelo de embeddings carregado com fallback para CPU")
            return embeddings
        logger.exception("Falha ao carregar modelo de embeddings")
        raise
    logger.info("Modelo de embeddings carregado com sucesso")
    return embeddings
