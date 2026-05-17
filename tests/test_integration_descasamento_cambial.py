"""Teste de integração: Teste 5 (Descasamento de Moedas) — composição de primitivas."""
import json
import pytest

from normer.agent.tools import aplicar_multiplicador_fpr


@pytest.mark.integration
def test_teste_5_descasamento_cambial_sem_hedge_via_multiplicador():
    """T5/AC5.3: Varejo (FPR base 75%) + descasamento cambial sem hedge.

    Composição: ``aplicar_multiplicador_fpr(fpr_atual=75, multiplicador=1.5,
    justificativa="...Art. 55...", teto=150)`` produz ``fpr_depois == 112.5``
    e a justificativa preservada no JSON cita literalmente Art. 55.
    """
    justificativa = (
        "Art. 55. Nas operações em que a moeda da operação de crédito é diferente "
        "da moeda da fonte primária de receita da contraparte, o FPR aplicável "
        "será multiplicado por 1,5 (um inteiro e cinco décimos), limitado ao teto "
        "de 150% (cento e cinquenta por cento)."
    )
    result = aplicar_multiplicador_fpr.invoke({
        "fpr_atual": 75.0,
        "multiplicador": 1.5,
        "justificativa": justificativa,
        "teto": 150.0,
    })

    parsed = json.loads(result)

    assert parsed["fpr_antes"] == 75.0
    assert parsed["fpr_depois"] == 112.5, (
        f"FPR esperado: 112.5%, obtido: {parsed['fpr_depois']}%"
    )
    assert "Art. 55" in parsed["justificativa"], (
        "Justificativa retornada deve preservar literalmente a citação do Art. 55"
    )


@pytest.mark.integration
def test_fpr_base_punitivo_preservado_sob_descasamento():
    """T5/AC5.3: substitui cobertura do Teste 6 legacy do cap punitivo.

    FPR base 1250% (punitivo) sob descasamento cambial sem hedge: o
    multiplicador 1,5× com teto 150% é no-op (semântica AC1.2), preservando
    o valor punitivo de entrada.
    """
    result = aplicar_multiplicador_fpr.invoke({
        "fpr_atual": 1250.0,
        "multiplicador": 1.5,
        "justificativa": "Art. 55 — descasamento cambial sem hedge",
        "teto": 150.0,
    })

    parsed = json.loads(result)

    assert parsed["fpr_antes"] == 1250.0
    assert parsed["fpr_depois"] == 1250.0, (
        f"FPR base punitivo 1250% foi rebaixado indevidamente para "
        f"{parsed['fpr_depois']}%"
    )
    assert "observacao" in parsed
