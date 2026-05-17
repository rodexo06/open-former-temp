"""Integration test: indexação e recuperação literal do Capítulo II (Arts. 23-26)
para contraparte soberana estrangeira (T5 do plano
2026-05-16-fpr-soberano-estrangeiro-mesma-moeda).

AC5.2: ``buscar_artigo`` deve retornar corpo não-vazio para cada um dos artigos
do Capítulo II individualmente — garantia de que a base de conhecimento
(chunking + FAISS) cobre o capítulo soberano. Skip se índice ausente.

================================================================================
MANUAL LIVE RUNBOOK (AC5.3 / AC5.4) — requires OPENAI_API_KEY; opt-in, NOT automated
================================================================================

1. Execute ``./run.sh`` e submeta o Cenário 15 (``OP-SOB-002``) do CSV de batch
   (``data/batch_cenarios_contraparte.csv``).

2. Verifique no parecer gerado:
   (a) cita literalmente algum dispositivo do Capítulo II (Arts. 23, 24, 25
       ou 26 — qualquer um, aplicável e literalmente citado);
   (b) NÃO cita Art. 41 como fundamentação primária;
   (c) NÃO aplica multiplicador do Art. 55 sobre uma base do Art. 41
       ignorando o capítulo soberano;
   (d) reporta Gap explícito quando atributo requerido está ausente
       (ex.: captação em moeda local, registro em subsidiária local,
       classificação externa de risco).

3. FPR aceitável: qualquer valor fundamentado literalmente em dispositivo do
   Capítulo II (0%, 20%, 50%, 100%, 150%, ou Gap reportado). O teste NÃO
   assere número específico — apenas a estrutura do parecer.

4. Re-execute os cenários históricos (``OP-PROBL-001`` ativo problemático;
   ``OP-CAMB-001`` descasamento cambial puro; precatório ``OP-PREC-*`` /
   Art. 84-A) e confirme que continuam produzindo o FPR previamente
   esperado. Registre resultados.
================================================================================
"""
from __future__ import annotations

import pytest

from normer.config import HASH_PATH, INDEX_PATH

pytestmark = pytest.mark.integration

CAPITULO_II_ARTIGOS = ["Art. 23", "Art. 24", "Art. 25", "Art. 26"]


@pytest.fixture(scope="module")
def vectorstore():
    if not INDEX_PATH.exists() or not HASH_PATH.exists():
        pytest.skip("Índice FAISS persistido ausente — pulando teste de integração.")
    from normer.rag.embeddings import build_embeddings
    from normer.rag.vectorstore import build_or_load_vectorstore

    return build_or_load_vectorstore(build_embeddings())


def test_capitulo_ii_artigos_estao_indexados_e_recuperaveis(vectorstore):
    """AC5.2: cada artigo do Capítulo II (23-26) deve ser recuperável
    individualmente via ``buscar_artigo`` com corpo não-vazio.
    """
    from normer.agent.tools import build_tools

    tools = build_tools(vectorstore)
    buscar_artigo = next(t for t in tools if t.name == "buscar_artigo")

    faltantes: list[str] = []
    for numero in CAPITULO_II_ARTIGOS:
        output = buscar_artigo.invoke({"numero_artigo": numero})
        body = output.replace(f"=== {numero} (Texto Completo) ===", "").strip()
        if "não encontrado" in output.lower() or not body:
            faltantes.append(numero)

    assert not faltantes, (
        f"Artigos do Capítulo II ausentes/vazios no índice FAISS: {faltantes}. "
        "Rebuild o índice e/ou reveja chunking."
    )
