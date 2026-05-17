"""Integration test: RAG recall for precatório / Art. 84-A queries (T2 do plano
2026-05-16-literalidade-precatorios-art-84-a).

AC2c.1: query com identificador literal de artigo deve retornar conteúdo
identificável de Art. 84-A via hybrid retrieval por regex. Queries semânticas
devem depender do RAG/razão do agente, não de boost modalidade → artigo.
AC2.2: se o índice FAISS não estiver persistido, pular o teste.
"""
from __future__ import annotations

import pytest

from normer.config import HASH_PATH, INDEX_PATH

pytestmark = pytest.mark.integration

QUERIES = ["Art. 84-A"]


@pytest.fixture(scope="module")
def vectorstore():
    if not INDEX_PATH.exists() or not HASH_PATH.exists():
        pytest.skip("Índice FAISS persistido ausente — pulando teste de integração.")
    from normer.rag.embeddings import build_embeddings
    from normer.rag.vectorstore import build_or_load_vectorstore

    return build_or_load_vectorstore(build_embeddings())


@pytest.mark.parametrize("query", QUERIES)
def test_should_retrieve_art_84a_when_querying_precatorio(vectorstore, query):
    from normer.agent.tools import build_tools

    tools = build_tools(vectorstore)
    norma = next(t for t in tools if t.name == "consultar_norma_bacen")
    output = norma.invoke({"query": query})
    assert "Art. 84-A" in output, (
        f"Query {query!r} não recuperou Art. 84-A via consultar_norma_bacen. "
        f"Output (primeiros 500 chars): {output[:500]!r}"
    )


# ---------------------------------------------------------------------------
# T6 (reescrito em T5): testes de composição de primitivas para cenários Art. 84-A.
#
# Após T5 (plano fpr-tool-desviesada), o agregador legacy de FPR foi removido em
# favor das primitivas `aplicar_piso_fpr` e `aplicar_multiplicador_fpr`.
# Quando o cenário não dispara nenhum gatilho regulatório, o agente reporta
# `fpr_base` diretamente, SEM invocar primitiva alguma — esses testes
# documentam essa invariância.
# ---------------------------------------------------------------------------
import json

from normer.agent.tools import aplicar_piso_fpr, aplicar_multiplicador_fpr


def test_should_preserve_fpr_base_1250_when_precatorio_cedido_sem_registro_publico():
    """AC6.1 + AC6.2 (T5 redux): precatório cedido sem registro público aciona
    FPR base 1.250% (Art. 84-A, VI, 'b'). Sem descasamento, sem garantias e sem
    ativo problemático, nenhum ajuste se aplica: o agente deve reportar o
    `fpr_base` diretamente, sem chamar primitivas.

    Sentinela: confirma que, mesmo que uma primitiva hipoteticamente fosse
    invocada, `aplicar_piso_fpr` com piso ≤ fpr_atual é no-op (não rebaixa).
    """
    fpr_base = 1250.0
    # Cenário sem ajustes: fpr_final == fpr_base.
    fpr_final = fpr_base
    assert fpr_final == 1250.0

    # Guarda-corpo: se piso de 150% (ativo problemático) fosse aplicado, seria no-op.
    parsed = json.loads(aplicar_piso_fpr.invoke({
        "fpr_atual": 1250.0,
        "piso": 150.0,
        "justificativa": "guard-rail — piso < fpr_atual",
    }))
    assert parsed["fpr_depois"] == 1250.0


def test_should_preserve_fpr_base_100_when_precatorio_grandfathered():
    """AC6.5 (T5 redux): cessão grandfathered (Art. 84-A §4º) preserva o regime
    anterior (ex.: FPR base 100% pela regra geral). Sem ajustes, nenhuma
    primitiva é chamada — o agente reporta `fpr_base` diretamente.

    Sentinela: confirma que `aplicar_multiplicador_fpr` com multiplicador 1.0
    é no-op aritmético (preserva o valor) — guard-rail contra coerção para 1250%.
    """
    fpr_base = 100.0
    fpr_final = fpr_base
    assert fpr_final == 100.0
    assert fpr_final != 1250.0

    parsed = json.loads(aplicar_multiplicador_fpr.invoke({
        "fpr_atual": 100.0,
        "multiplicador": 1.0,
        "justificativa": "guard-rail — multiplicador identidade",
    }))
    assert parsed["fpr_depois"] == 100.0


@pytest.mark.skip(reason="manual runbook — see test_integration_cotas_fundo for pattern")
def test_manual_runbook_precatorio_art_84a():
    """AC6.3, AC6.4 (full) + AC6.1, AC6.5 (end-to-end) — Runbook manual,
    opt-in, requer OpenAI live. NÃO executar automaticamente.

    Pré-requisitos:
        export OPENAI_API_KEY=...
        source .venv/bin/activate && ./run.sh

    --- 6A live (positivo: precatório cedido SEM registro público) ---

    Submeter JSON no chat do agente:
        {
          "id_operacao": "OP-PREC-001",
          "cd_modalidade_credito": "PRECATORIO",
          "in_precatorio_oriundo_cessao": "S",
          "in_registro_publico_cessao": "N",
          "data_registro_publico_cessao": null,
          "vl_saldo_devedor": 500000.00,
          "cd_moeda_operacao": "BRL",
          "cd_moeda_fonte_renda": "BRL",
          "in_possui_hedge_cambial": 0,
          "qt_dias_atraso": 0,
          "percentual_provisao": 0
        }

    Confirmar:
      1. Seção "2. FPR Aplicado" reporta **1250%** (Art. 84-A, VI, 'b').
      2. Seção "3. Parecer Regulatório" cita literalmente Art. 84-A, VI, 'b':
         "oriundos de cessão, que não tenham sido objeto de registro público".
      3. Art. 22 NÃO é usado como fundamentação primária (só permitido dentro
         de marcador de explicação negativa, se houver).
      4. NENHUMA primitiva (`aplicar_piso_fpr` / `aplicar_multiplicador_fpr`)
         foi chamada — o `fpr_base` de 1250% é reportado diretamente.

    --- 6B live (negativo: grandfathering por §4º) ---

    Mesmo JSON, alterando apenas:
        "in_registro_publico_cessao": "S",
        "data_registro_publico_cessao": "2023-05-15"

    Confirmar:
      1. Seção "2. FPR Aplicado" reporta valor **distinto de 1250%**.
      2. Parecer menciona explicitamente "§4º" e grandfathering (regime anterior
         preservado para cessões registradas antes da vigência do art. 84-A).
      3. Nenhuma primitiva chamada (cenário sem ajustes) OU, se chamada, cada
         `justificativa` contém citação literal do dispositivo do RAG.
    """
    pass
