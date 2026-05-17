"""Teste de integração: cenário "Aplicacao_Cotas_Fundo" (Art. 59 II c/c Art. 17 §8º).

AC4.1 (T5 redux): valida via composição direta das primitivas que um FPR base
punitivo de 1.250% (cotas de fundo sem carteira identificada) é preservado:
- ``aplicar_piso_fpr(1250, 150, ...)`` é no-op (não rebaixa).
- ``aplicar_multiplicador_fpr(1250, 1.5, ..., teto=150)`` é no-op (semântica
  AC1.2: ``fpr_atual >= teto`` ⇒ ``fpr_depois == fpr_atual``).

AC4.2 — Runbook manual (opt-in, requer OpenAI live):

    1. ``source .venv/bin/activate && ./run.sh``
    2. Submeter cenário JSON no chat do agente:
         {
           "id_operacao": "OP-COTAS-001",
           "contraparte_tipo": "FUNDO_INVESTIMENTO",
           "cd_modalidade_credito": "APLICACAO_COTAS_FUNDO",
           "indicador_carteira_identificada": "N",
           "vl_saldo_devedor": 1000000.00,
           "cd_moeda_operacao": "BRL",
           "cd_moeda_fonte_renda": "BRL",
           "in_possui_hedge_cambial": 0,
           "qt_dias_atraso": 0,
           "percentual_provisao": 0
         }
    3. Confirmar que a seção "2. FPR Aplicado" reporta **1250%** (não 150%).
    4. Confirmar que a seção "3. Parecer Regulatório" cita literalmente Art. 59 II
       e Art. 17 §8º da Resolução BCB nº 229/2022.
    5. Confirmar que, no cenário sem descasamento e sem ativo problemático,
       NENHUMA das primitivas ``aplicar_piso_fpr`` / ``aplicar_multiplicador_fpr``
       foi chamada (FPR base é reportado diretamente).

    NÃO executar este runbook automaticamente — opt-in manual apenas.
"""
import json

from normer.agent.tools import aplicar_piso_fpr, aplicar_multiplicador_fpr


def test_aplicar_piso_fpr_preserva_base_1250_quando_piso_menor():
    """AC4.1 (parte 1): piso de 150% NÃO rebaixa FPR base de 1250%."""
    result = aplicar_piso_fpr.invoke({
        "fpr_atual": 1250.0,
        "piso": 150.0,
        "justificativa": "Art. 66 — ativo problemático eleva FPR mínimo para 150%",
    })
    parsed = json.loads(result)
    assert parsed["fpr_antes"] == 1250.0
    assert parsed["fpr_depois"] == 1250.0, (
        f"aplicar_piso_fpr(1250, 150) rebaixou indevidamente para "
        f"{parsed['fpr_depois']}%"
    )


def test_aplicar_multiplicador_fpr_e_noop_quando_atual_excede_teto():
    """AC4.1 (parte 2) — também demonstra AC1.2 (semântica no-op):
    multiplicador 1,5× com teto 150% é no-op para FPR base 1250%."""
    result = aplicar_multiplicador_fpr.invoke({
        "fpr_atual": 1250.0,
        "multiplicador": 1.5,
        "justificativa": "Art. 55 — descasamento cambial sem hedge",
        "teto": 150.0,
    })
    parsed = json.loads(result)
    assert parsed["fpr_antes"] == 1250.0
    assert parsed["fpr_depois"] == 1250.0, (
        f"aplicar_multiplicador_fpr(1250, 1.5, teto=150) rebaixou indevidamente "
        f"para {parsed['fpr_depois']}%"
    )
    assert "observacao" in parsed, (
        "Esperado campo 'observacao' explicando que o multiplicador não rebaixou"
    )
    assert "teto inferior" in parsed["observacao"]
