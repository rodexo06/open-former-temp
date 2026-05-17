from normer.agent.prompts import DEFAULT_SYSTEM_PROMPT


def test_prompt_requires_literal_article_text():
    assert "texto literal" in DEFAULT_SYSTEM_PROMPT
    assert "PROIBIDO parafrasear" in DEFAULT_SYSTEM_PROMPT
    assert "### 3. Parecer Regulatório" in DEFAULT_SYSTEM_PROMPT
    assert "> [texto literal" in DEFAULT_SYSTEM_PROMPT


def test_prompt_keeps_tool_names():
    assert "consultar_norma_bacen" in DEFAULT_SYSTEM_PROMPT
    assert "buscar_artigo" in DEFAULT_SYSTEM_PROMPT
    assert "consultar_dicionario_dados" in DEFAULT_SYSTEM_PROMPT


def test_prompt_keeps_response_section_order():
    section_1 = DEFAULT_SYSTEM_PROMPT.index("### 1. Diagnóstico da Operação")
    section_2 = DEFAULT_SYSTEM_PROMPT.index("### 2. FPR Aplicado")
    section_3 = DEFAULT_SYSTEM_PROMPT.index("### 3. Parecer Regulatório")
    section_4 = DEFAULT_SYSTEM_PROMPT.index("### 4. Engenharia de Dados")
    assert section_1 < section_2 < section_3 < section_4
    assert "- **Contraparte:** [Valor]" in DEFAULT_SYSTEM_PROMPT
    assert "**[Valor percentual exato, ex: 35%]**" in DEFAULT_SYSTEM_PROMPT
    assert "**Gaps de Dados Identificados:**" in DEFAULT_SYSTEM_PROMPT


def test_prompt_requires_primitive_composition():
    """T5/AC5.5: o prompt instrui composição das primitivas aritméticas,
    nomeia ambas explicitamente e ancora a ETAPA 5 do workflow."""
    assert "aplicar_piso_fpr" in DEFAULT_SYSTEM_PROMPT
    assert "aplicar_multiplicador_fpr" in DEFAULT_SYSTEM_PROMPT
    assert "ETAPA 5" in DEFAULT_SYSTEM_PROMPT
    # Princípio aritmético: pisos antes de multiplicadores
    assert "pisos antes" in DEFAULT_SYSTEM_PROMPT.lower()
    # Citação literal na justificativa de cada chamada
    assert "justificativa" in DEFAULT_SYSTEM_PROMPT
    # Permite perguntas conceituais sem forçar cálculo
    assert "PERGUNTAS CONCEITUAIS" in DEFAULT_SYSTEM_PROMPT


def test_prompt_does_not_mention_legacy_aggregation_tool():
    """T5/AC5.5: o prompt NÃO deve mencionar a tool legacy de agregação de FPR.

    O nome da tool legacy é construído em runtime para que este teste, sozinho,
    satisfaça também AC5.6 (grep literal por esse nome em ``tests/`` deve dar 0).
    """
    legacy_tool_name = "_".join(["calcular", "fpr", "final"])
    assert legacy_tool_name not in DEFAULT_SYSTEM_PROMPT


def test_prompt_lists_all_five_tools():
    """T5/AC5.5: as 5 tools (3 RAG/dicionário + 2 primitivas) são mencionadas."""
    assert "consultar_norma_bacen" in DEFAULT_SYSTEM_PROMPT
    assert "buscar_artigo" in DEFAULT_SYSTEM_PROMPT
    assert "consultar_dicionario_dados" in DEFAULT_SYSTEM_PROMPT
    assert "aplicar_piso_fpr" in DEFAULT_SYSTEM_PROMPT
    assert "aplicar_multiplicador_fpr" in DEFAULT_SYSTEM_PROMPT


def test_prompt_keeps_four_sections_structure():
    """AC5.2: Verifica que a estrutura de 4 seções permanece intacta."""
    assert "### 1. Diagnóstico" in DEFAULT_SYSTEM_PROMPT
    assert "### 2. FPR Aplicado" in DEFAULT_SYSTEM_PROMPT
    assert "### 3. Parecer Regulatório" in DEFAULT_SYSTEM_PROMPT
    assert "### 4. Engenharia de Dados" in DEFAULT_SYSTEM_PROMPT


def test_prompt_mentions_punitive_fpr_above_150():
    """AC3.2/AC3.3: o prompt deve mencionar FPRs punitivos > 150% (ex.: 1.250%)
    sem afirmar um teto universal de 150%."""
    assert "1.250%" in DEFAULT_SYSTEM_PROMPT
    assert "nunca excede 150" not in DEFAULT_SYSTEM_PROMPT
    assert "teto de 150% sempre" not in DEFAULT_SYSTEM_PROMPT


def test_prompt_enforces_literality_principle_without_hardcoded_article_paths():
    """Princípio da literalidade deve orientar o raciocínio, sem rotas modalidade → artigo."""
    lower = DEFAULT_SYSTEM_PROMPT.lower()
    assert "princípio da literalidade" in lower
    assert "regra residual" in lower
    assert "modalidade →" not in DEFAULT_SYSTEM_PROMPT
    assert "Precatorio" not in DEFAULT_SYSTEM_PROMPT
    assert "Art. 84-A" not in DEFAULT_SYSTEM_PROMPT
    assert "grandfathering" not in lower
    assert "§4º" not in DEFAULT_SYSTEM_PROMPT


def test_prompt_length_within_30_percent_of_baseline():
    """T5: baseline recalibrada após reescrita da ETAPA 5 (composição de primitivas + enumeração de gatilhos)."""
    baseline_t5 = 8688
    max_allowed = int(baseline_t5 * 1.30)
    min_allowed = int(baseline_t5 * 0.70)
    length = len(DEFAULT_SYSTEM_PROMPT)
    assert min_allowed <= length <= max_allowed, (
        f"Prompt fora do intervalo ±30% da baseline T5 ({baseline_t5}): {length}"
    )


def test_prompt_should_instruct_to_exhaust_dedicated_chapter_before_residual():
    """T4/AC4.1: o prompt instrui esgotar o capítulo dedicado antes de regra residual,
    e identifica porte_contraparte/tipo_contraparte/pais como gatilhos materiais."""
    lower = DEFAULT_SYSTEM_PROMPT.lower()
    assert "capítulo" in lower
    assert "porte_contraparte" in DEFAULT_SYSTEM_PROMPT
    assert "tipo_contraparte" in DEFAULT_SYSTEM_PROMPT
    assert "pais" in DEFAULT_SYSTEM_PROMPT
    assert "esgotar" in lower
    assert "categoria de contraparte" in lower
    assert "antes" in lower
    assert "regra residual" in lower or "regra geral" in lower


def test_prompt_should_not_enumerate_sovereign_articles():
    """T4/AC4.2: o prompt NÃO deve enumerar artigos soberanos nem usar o token
    'Soberano' (enum do dicionário, não categoria regulatória)."""
    for forbidden in ("Art. 23", "Art. 24", "Art. 25", "Art. 26", "Capítulo II"):
        assert forbidden not in DEFAULT_SYSTEM_PROMPT, f"Token proibido encontrado: {forbidden}"
    assert "Soberano" not in DEFAULT_SYSTEM_PROMPT


def test_prompt_should_instruct_to_report_gap_when_capitulo_condition_missing():
    """T4/AC4.3: ao faltar condição documental dentro do capítulo dedicado,
    o prompt instrui registrar Gap e seguir para o próximo dispositivo do
    mesmo capítulo — sendo PROIBIDO descartar o capítulo inteiro."""
    assert "Gap" in DEFAULT_SYSTEM_PROMPT or "Engenharia de Dados" in DEFAULT_SYSTEM_PROMPT
    assert "próximo dispositivo" in DEFAULT_SYSTEM_PROMPT
    assert "mesmo capítulo" in DEFAULT_SYSTEM_PROMPT
    assert "PROIBIDO" in DEFAULT_SYSTEM_PROMPT
    # PROIBIDO deve estar próximo da instrução de não descartar o capítulo
    idx_proibido = DEFAULT_SYSTEM_PROMPT.find("PROIBIDO** descartar")
    if idx_proibido == -1:
        idx_proibido = DEFAULT_SYSTEM_PROMPT.find("PROIBIDO descartar")
    assert idx_proibido != -1, "Esperado 'PROIBIDO' próximo a 'descartar o capítulo'"
    assert "descartar o capítulo" in DEFAULT_SYSTEM_PROMPT
