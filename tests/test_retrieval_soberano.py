"""Retrieval baseline para queries soberanas (plano 2026-05-16-fpr-soberano-estrangeiro-mesma-moeda T1).

AC1.1: queries semânticas sobre exposição soberana devem trazer Arts. 23, 24 e 25
do Capítulo II via ``consultar_norma_bacen`` (top-k default).
AC1.3: skip se índice FAISS ausente — mesmo padrão de tests/test_integration_*.py.
"""
from __future__ import annotations

import pytest

from normer.config import HASH_PATH, INDEX_PATH

pytestmark = pytest.mark.integration

QUERIES = [
    "exposição a governo central estrangeiro em moeda local da jurisdição",
    "FPR contraparte soberana",
]

REQUIRED_ARTICLES = ["Art. 23", "Art. 24", "Art. 25"]


@pytest.fixture(scope="module")
def vectorstore():
    if not INDEX_PATH.exists() or not HASH_PATH.exists():
        pytest.skip("Índice FAISS persistido ausente — pulando teste de integração.")
    from normer.rag.embeddings import build_embeddings
    from normer.rag.vectorstore import build_or_load_vectorstore

    return build_or_load_vectorstore(build_embeddings())


@pytest.mark.xfail(
    strict=False,
    reason="Documented RAG baseline gap for sovereign queries (Cap. II) — see plan §8",
)
@pytest.mark.parametrize("query", QUERIES)
def test_retrieval_should_surface_capitulo_ii_for_sovereign_query(vectorstore, query):
    from normer.agent.tools import build_tools

    tools = build_tools(vectorstore)
    norma = next(t for t in tools if t.name == "consultar_norma_bacen")
    output = norma.invoke({"query": query})
    missing = [art for art in REQUIRED_ARTICLES if art not in output]
    assert not missing, (
        f"Query {query!r} não recuperou {missing} via consultar_norma_bacen. "
        f"Output (primeiros 800 chars): {output[:800]!r}"
    )
