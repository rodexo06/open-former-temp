"""FAISS vectorstore lifecycle: load if cached, otherwise build and persist.

Cache é invalidado pelo hash MD5 do texto fonte e pela versão do chunking.
"""
from __future__ import annotations

import threading
from functools import wraps

from langchain_community.vectorstores import FAISS
from langchain_core.embeddings import Embeddings

from normer.config import (
    HASH_PATH,
    INDEX_DIR,
    INDEX_PATH,
    SOURCE_FILE,
    VECTORSTORE_DEVICE,
    VECTORSTORE_GPU_ID,
)
from normer.logging_setup import get_logger
from normer.rag.chunking import CHUNKING_STRATEGY_VERSION, split_by_normative_structure
from normer.rag.hashing import calculate_versioned_file_hash

logger = get_logger(__name__)

_GPU_WRAPPED_METHODS = (
    "similarity_search",
    "similarity_search_with_score",
    "similarity_search_by_vector",
    "max_marginal_relevance_search",
    "max_marginal_relevance_search_by_vector",
)


def _load_faiss_module():
    import faiss

    return faiss


def _faiss_gpu_supported(faiss_module) -> bool:
    return hasattr(faiss_module, "StandardGpuResources") and hasattr(
        faiss_module,
        "index_cpu_to_gpu",
    )


def _install_gpu_thread_lock(vectorstore: FAISS) -> None:
    if getattr(vectorstore, "_faiss_gpu_lock", None) is not None:
        return

    lock = threading.RLock()

    for method_name in _GPU_WRAPPED_METHODS:
        method = getattr(vectorstore, method_name, None)
        if not callable(method):
            continue

        @wraps(method)
        def locked_method(*args, _method=method, **kwargs):
            with lock:
                return _method(*args, **kwargs)

        setattr(vectorstore, method_name, locked_method)

    vectorstore._faiss_gpu_lock = lock


def _maybe_enable_faiss_gpu(vectorstore: FAISS) -> FAISS:
    """Move o índice FAISS para GPU quando o runtime suportar isso."""
    if VECTORSTORE_DEVICE == "cpu":
        logger.info("VECTORSTORE_DEVICE=cpu — mantendo índice FAISS em CPU")
        return vectorstore

    try:
        faiss = _load_faiss_module()
    except Exception:
        logger.debug("Falha ao importar faiss para runtime GPU", exc_info=True)
        return vectorstore

    if not _faiss_gpu_supported(faiss):
        logger.info("Runtime FAISS sem suporte a GPU detectado — mantendo índice em CPU")
        return vectorstore

    index = getattr(vectorstore, "index", None)
    if index is None:
        logger.warning("Vectorstore sem atributo index; ignorando migração FAISS para GPU")
        return vectorstore

    try:
        resources = faiss.StandardGpuResources()
        gpu_index = faiss.index_cpu_to_gpu(resources, VECTORSTORE_GPU_ID, index)
    except Exception:
        logger.exception(
            "Falha ao mover índice FAISS para GPU %s; mantendo CPU",
            VECTORSTORE_GPU_ID,
        )
        return vectorstore

    vectorstore.index = gpu_index
    vectorstore._faiss_gpu_resources = resources
    vectorstore._faiss_runtime_device = "cuda"
    _install_gpu_thread_lock(vectorstore)
    logger.info("Índice FAISS movido para GPU %s", VECTORSTORE_GPU_ID)
    return vectorstore


def build_or_load_vectorstore(embeddings: Embeddings) -> FAISS:
    """Carrega o índice FAISS persistido ou reconstrói se o fonte mudou."""
    current_hash = calculate_versioned_file_hash(SOURCE_FILE, CHUNKING_STRATEGY_VERSION)

    if INDEX_PATH.exists() and HASH_PATH.exists():
        stored_hash = HASH_PATH.read_text().strip()
        if stored_hash == current_hash:
            logger.info("Carregando índice FAISS persistido em %s", INDEX_PATH)
            vectorstore = FAISS.load_local(
                str(INDEX_PATH),
                embeddings,
                allow_dangerous_deserialization=True,
            )
            return _maybe_enable_faiss_gpu(vectorstore)

    logger.info("Índice ausente ou desatualizado — reconstruindo a partir de %s",
                SOURCE_FILE)
    text = SOURCE_FILE.read_text(encoding="utf-8")
    splits = split_by_normative_structure(text)
    logger.info("Gerados %d chunks estruturados", len(splits))

    vectorstore = FAISS.from_documents(splits, embeddings)

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    vectorstore.save_local(str(INDEX_PATH))
    HASH_PATH.write_text(current_hash)
    logger.info("Índice FAISS salvo em %s", INDEX_PATH)

    return _maybe_enable_faiss_gpu(vectorstore)
