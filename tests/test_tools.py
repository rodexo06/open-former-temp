import json

from langchain_core.documents import Document

from normer.agent.tools import (
    build_tools,
    _extract_article_citations,
    _extract_article_mentions,
)


_LONG_CONTENT = "Art. 4º " + ("conteúdo integral da norma " * 160) + "FIM_DO_TRECHO"


class _DummyVectorstore:
    def as_retriever(self, **kwargs):
        return self

    def invoke(self, query):
        return [
            Document(
                page_content=_LONG_CONTENT,
                metadata={"artigo": "Art. 4º", "capitulo": "CAPÍTULO I", "titulo": "TÍTULO I"},
            )
        ]

    def similarity_search(self, query, k=10, filter=None):
        return [
            Document(
                page_content=_LONG_CONTENT,
                metadata={"artigo": "Art. 4º", "capitulo": "CAPÍTULO I", "titulo": "TÍTULO I"},
            )
        ]


def _get_tool(tools, name):
    for t in tools:
        if t.name == name:
            return t
    raise AssertionError(f"tool {name} not found")


def test_tool_names_preserved():
    tools = build_tools(_DummyVectorstore())
    names = {t.name for t in tools}
    assert names == {
        "consultar_norma_bacen",
        "buscar_artigo",
        "consultar_dicionario_dados",
        "aplicar_piso_fpr",
        "aplicar_multiplicador_fpr",
    }


def test_tool_docstrings_first_line():
    tools = build_tools(_DummyVectorstore())
    norma = _get_tool(tools, "consultar_norma_bacen")
    assert "busca por similaridade" in norma.description.lower()
    artigo = _get_tool(tools, "buscar_artigo")
    assert "texto completo de um artigo" in artigo.description.lower()
    dic = _get_tool(tools, "consultar_dicionario_dados")
    assert "dicionário de dados" in dic.description.lower()


def test_consultar_dicionario_filtro_garantia():
    tools = build_tools(_DummyVectorstore())
    dic = _get_tool(tools, "consultar_dicionario_dados")
    result = dic.invoke({"filtro": "garantia"})
    parsed = json.loads(result)
    assert isinstance(parsed, list) and len(parsed) >= 1
    blob = json.dumps(parsed).lower()
    assert "garantia" in blob


def test_consultar_dicionario_filtro_inexistente():
    tools = build_tools(_DummyVectorstore())
    dic = _get_tool(tools, "consultar_dicionario_dados")
    result = dic.invoke({"filtro": "inexistente_xyz"})
    assert result == "Nenhuma coluna encontrada para o(s) filtro(s)."


def test_consultar_norma_bacen_does_not_truncate_page_content():
    tools = build_tools(_DummyVectorstore())
    norma = _get_tool(tools, "consultar_norma_bacen")
    result = norma.invoke({"query": "exposição"})
    assert "FIM_DO_TRECHO" in result
    assert _LONG_CONTENT in result


def test_buscar_artigo_returns_full_text():
    tools = build_tools(_DummyVectorstore())
    artigo = _get_tool(tools, "buscar_artigo")
    result = artigo.invoke({"numero_artigo": "Art. 4"})
    assert "FIM_DO_TRECHO" in result
    assert _LONG_CONTENT in result


def test_dicionario_contains_hedge_field():
    """Valida que a coluna indicador_hedge_cambial existe no dicionário."""
    from normer.config import DICIONARIO_PATH
    with open(DICIONARIO_PATH, "r", encoding="utf-8") as fh:
        dicionario = json.load(fh)
    
    hedge_entry = next(
        (col for col in dicionario
         if col.get("tabela") == "operacao_credito"
         and col.get("coluna") == "indicador_hedge_cambial"),
        None
    )
    assert hedge_entry is not None, "coluna indicador_hedge_cambial não encontrada"
    assert hedge_entry["tipo"] == "string"
    assert "Art. 55" in hedge_entry["descricao"]


def test_consultar_dicionario_filters_hedge():
    """Valida que consultar_dicionario_dados retorna indicador_hedge_cambial ao filtrar por 'hedge'."""
    tools = build_tools(_DummyVectorstore())
    dic = _get_tool(tools, "consultar_dicionario_dados")
    result = dic.invoke({"filtro": "hedge"})
    parsed = json.loads(result)
    assert isinstance(parsed, list) and len(parsed) >= 1
    
    hedge_found = any(
        col.get("coluna") == "indicador_hedge_cambial"
        for col in parsed
    )
    assert hedge_found, "consultar_dicionario_dados('hedge') não retornou indicador_hedge_cambial"


def test_build_tools_returns_five_tools():
    """Verifica que build_tools retorna as 5 tools (3 RAG/dicionário + 2 primitivas FPR)."""
    tools = build_tools(_DummyVectorstore())
    assert len(tools) == 5
    names = {t.name for t in tools}
    assert names == {
        "consultar_norma_bacen",
        "buscar_artigo",
        "consultar_dicionario_dados",
        "aplicar_piso_fpr",
        "aplicar_multiplicador_fpr",
    }


# === T5: extração de citações cruzadas de artigos ===

def test_extrai_citacoes_simples():
    """AC5.1: detecta citação única 'Art. N' ignorando incisos."""
    assert _extract_article_citations("conforme Art. 59, inciso II") == ["Art. 59"]


def test_extrai_citacoes_multiplas_e_dedupe():
    """AC5.2: preserva ordem de primeira ocorrência e remove duplicatas."""
    texto = "Art. 17, Art. 59 II e novamente Art. 17"
    assert _extract_article_citations(texto) == ["Art. 17", "Art. 59"]


def test_extrai_citacoes_ignora_self():
    """AC5.3: parâmetro `exclude` remove o próprio artigo da lista."""
    texto = "Art. 17 menciona Art. 59"
    assert _extract_article_citations(texto, exclude="Art. 17") == ["Art. 59"]


def test_extrai_citacoes_ignora_outras_normas():
    """AC5.4: citações de outras normas (Lei, Decreto, Resolução != 229/2022) são ignoradas."""
    texto = "Art. 1º da Lei nº 4.595/1964 e Art. 2º do Decreto nº 10.000"
    assert _extract_article_citations(texto) == []


# === T7: expansão de citações cruzadas em consultar_norma_bacen ===

class _MultiArticleVectorstore:
    """Dummy vectorstore com múltiplos artigos para testar expansão de citações."""

    def __init__(self, docs_for_retrieve, all_docs):
        self._docs_for_retrieve = docs_for_retrieve
        self._all_docs = all_docs

    def as_retriever(self, **kwargs):
        return self

    def invoke(self, query):
        return self._docs_for_retrieve

    def similarity_search(self, query, k=10, filter=None):
        return self._all_docs


def test_consultar_norma_bacen_anexa_artigos_citados():
    """AC7.1: artigos citados presentes no vectorstore são anexados ao resultado."""
    art17 = Document(
        page_content="Art. 17. Aplica-se o disposto no Art. 59 nos casos descritos.",
        metadata={"artigo": "Art. 17", "capitulo": "CAPÍTULO II", "titulo": "TÍTULO I"},
    )
    art59 = Document(
        page_content="Art. 59. TEXTO_INTEGRAL_ART_59 sobre cotas de fundo.",
        metadata={"artigo": "Art. 59", "capitulo": "CAPÍTULO IV", "titulo": "TÍTULO II"},
    )
    vs = _MultiArticleVectorstore(docs_for_retrieve=[art17], all_docs=[art17, art59])
    tools = build_tools(vs)
    norma = _get_tool(tools, "consultar_norma_bacen")
    result = norma.invoke({"query": "cotas de fundo"})
    assert "Art. 17" in result
    assert "--- Artigo citado: Art. 59 ---" in result
    assert "TEXTO_INTEGRAL_ART_59" in result


def test_consultar_norma_bacen_sinaliza_citacao_nao_encontrada():
    """AC7.2: citações não resolvidas geram marcador explícito."""
    art17 = Document(
        page_content="Art. 17. Vide Art. 59 para detalhes adicionais.",
        metadata={"artigo": "Art. 17", "capitulo": "CAPÍTULO II", "titulo": "TÍTULO I"},
    )
    vs = _MultiArticleVectorstore(docs_for_retrieve=[art17], all_docs=[art17])
    tools = build_tools(vs)
    norma = _get_tool(tools, "consultar_norma_bacen")
    result = norma.invoke({"query": "cotas"})
    assert "[CITAÇÃO NÃO RESOLVIDA: Art. 59]" in result


def test_consultar_norma_bacen_limita_profundidade():
    """AC7.3: expansão é limitada a 1 hop — citações dentro de artigos citados não expandem."""
    art17 = Document(
        page_content="Art. 17. Vide Art. 59.",
        metadata={"artigo": "Art. 17", "capitulo": "CAPÍTULO II", "titulo": "TÍTULO I"},
    )
    art59 = Document(
        page_content="Art. 59. Conforme Art. 99 deste regulamento.",
        metadata={"artigo": "Art. 59", "capitulo": "CAPÍTULO IV", "titulo": "TÍTULO II"},
    )
    art99 = Document(
        page_content="Art. 99. PROFUNDIDADE_DOIS_NAO_ESPERADA texto.",
        metadata={"artigo": "Art. 99", "capitulo": "CAPÍTULO V", "titulo": "TÍTULO III"},
    )
    vs = _MultiArticleVectorstore(
        docs_for_retrieve=[art17],
        all_docs=[art17, art59, art99],
    )
    tools = build_tools(vs)
    norma = _get_tool(tools, "consultar_norma_bacen")
    result = norma.invoke({"query": "x"})
    assert "--- Artigo citado: Art. 59 ---" in result
    assert "--- Artigo citado: Art. 99 ---" not in result
    assert "PROFUNDIDADE_DOIS_NAO_ESPERADA" not in result


# === T2c: hybrid retrieval — extração de menções literais a artigo ===

def test_extract_article_mentions_simples():
    """AC2c.3: detecta 'Art. N' isolado."""
    assert _extract_article_mentions("Art. 22") == ["Art. 22"]


def test_extract_article_mentions_sufixo_letra():
    """AC2c.3: detecta sufixo '-A' (ex.: Art. 84-A)."""
    assert _extract_article_mentions("preciso do Art. 84-A") == ["Art. 84-A"]


def test_extract_article_mentions_outro_sufixo_letra():
    """AC2c.3: detecta sufixo '-A' em outro artigo (Art. 21-A)."""
    assert _extract_article_mentions("Art. 21-A trata de hedge") == ["Art. 21-A"]


def test_extract_article_mentions_ordinal_documented_behavior():
    """AC2c.3: 'Art. 5º' extrai como 'Art. 5' (o ordinal não faz parte do número).

    Comportamento documentado e aceitável: ``_fetch_full_article`` usa
    ``startswith`` no metadata ``artigo``, então casa "Art. 5", "Art. 5º",
    "Art. 50" etc. Falsos positivos são benignos no caminho de injeção
    porque artigos inexistentes são silenciosamente ignorados.
    """
    assert _extract_article_mentions("Art. 5º") == ["Art. 5"]


def test_extract_article_mentions_multiplas_preserva_ordem_e_dedupe():
    """AC2c.3: múltiplas menções preservam ordem de primeira ocorrência e deduplica."""
    texto = "primeiro Art. 22, depois Art. 84-A e novamente Art. 22"
    assert _extract_article_mentions(texto) == ["Art. 22", "Art. 84-A"]


def test_extract_article_mentions_sem_match():
    """AC2c.3: texto sem padrão retorna lista vazia."""
    assert _extract_article_mentions("FPR para varejo com garantia") == []


def test_extract_article_mentions_case_insensitive():
    """AC2c.3: case-insensitive (suporta 'art.' minúsculo)."""
    assert _extract_article_mentions("art. 84-a") == ["Art. 84-A"]


def test_consultar_norma_bacen_nao_boost_por_modalidade_precatorio():
    """Guardrail: modalidade sem menção literal a artigo não injeta artigo hard-coded."""
    art_irrelevante = Document(
        page_content="Texto sobre outra modalidade qualquer.",
        metadata={"artigo": "Art. 50", "capitulo": "CAPÍTULO X", "titulo": "TÍTULO Y"},
    )
    art_84a = Document(
        page_content="Art. 84-A. TEXTO_INTEGRAL_ART_84A sobre precatório.",
        metadata={"artigo": "Art. 84-A", "capitulo": "CAPÍTULO P", "titulo": "TÍTULO P"},
    )
    vs = _MultiArticleVectorstore(
        docs_for_retrieve=[art_irrelevante],
        all_docs=[art_irrelevante, art_84a],
    )
    tools = build_tools(vs)
    norma = _get_tool(tools, "consultar_norma_bacen")
    result = norma.invoke({"query": "precatório cessão sem registro"})
    assert "TEXTO_INTEGRAL_ART_84A" not in result
    assert "injetado por hybrid retrieval" not in result
    assert "Art. 84-A" not in result


def test_consultar_norma_bacen_boost_por_regex_de_artigo():
    """AC2c.4 (complemento): query com 'Art. 84-A' injeta o artigo via regex."""
    art_irrelevante = Document(
        page_content="Texto sobre outra coisa.",
        metadata={"artigo": "Art. 10", "capitulo": "CAPÍTULO X", "titulo": "TÍTULO Y"},
    )
    art_84a = Document(
        page_content="Art. 84-A. TEXTO_INTEGRAL_ART_84A precatório.",
        metadata={"artigo": "Art. 84-A", "capitulo": "CAPÍTULO P", "titulo": "TÍTULO P"},
    )
    vs = _MultiArticleVectorstore(
        docs_for_retrieve=[art_irrelevante],
        all_docs=[art_irrelevante, art_84a],
    )
    tools = build_tools(vs)
    norma = _get_tool(tools, "consultar_norma_bacen")
    result = norma.invoke({"query": "Art. 84-A"})
    assert "TEXTO_INTEGRAL_ART_84A" in result
    assert "injetado por hybrid retrieval" in result


def test_consultar_norma_bacen_boost_silencia_artigo_inexistente():
    """AC2c.4 (complemento): artigo mencionado mas ausente do índice é silenciosamente ignorado."""
    art_irrelevante = Document(
        page_content="Texto qualquer.",
        metadata={"artigo": "Art. 10", "capitulo": "CAPÍTULO X", "titulo": "TÍTULO Y"},
    )
    vs = _MultiArticleVectorstore(
        docs_for_retrieve=[art_irrelevante],
        all_docs=[art_irrelevante],
    )
    tools = build_tools(vs)
    norma = _get_tool(tools, "consultar_norma_bacen")
    result = norma.invoke({"query": "Art. 999"})
    # Sem marcador de erro nem injeção; output contém apenas o doc original.
    assert "injetado por hybrid retrieval" not in result
    assert "Art. 999" not in result
    assert "Art. 10" in result


def test_consultar_norma_bacen_boost_nao_duplica_artigo_ja_recuperado():
    """AC2c.2: se o artigo alvo já está nos docs recuperados, não injeta de novo."""
    art_84a = Document(
        page_content="Art. 84-A. TEXTO_ORIGINAL_84A precatório.",
        metadata={"artigo": "Art. 84-A", "capitulo": "CAPÍTULO P", "titulo": "TÍTULO P"},
    )
    vs = _MultiArticleVectorstore(
        docs_for_retrieve=[art_84a],
        all_docs=[art_84a],
    )
    tools = build_tools(vs)
    norma = _get_tool(tools, "consultar_norma_bacen")
    result = norma.invoke({"query": "Art. 84-A precatório"})
    assert "injetado por hybrid retrieval" not in result
    assert result.count("TEXTO_ORIGINAL_84A") == 1


# === T4 (plan 2026-05-16): novos campos de precatório no dicionário ===

_PRECATORIO_EXPECTED_COLUMNS = {
    "modalidade_credito",
    "origem_aquisicao",
    "indicador_registro_publico_cessao",
    "data_registro_publico_cessao",
    "data_registro_balanco",
}

_PRECATORIO_NEW_COLUMNS = _PRECATORIO_EXPECTED_COLUMNS - {"modalidade_credito"}


def test_consultar_dicionario_dados_should_return_precatorio_fields_when_filter_is_precatorio():
    """AC3.2: filtro 'precatorio' retorna ao menos as 5 colunas do regime Art. 84-A."""
    tools = build_tools(_DummyVectorstore())
    dic = _get_tool(tools, "consultar_dicionario_dados")
    result = dic.invoke({"filtro": "precatorio"})
    parsed = json.loads(result)
    assert isinstance(parsed, list)
    colunas_retornadas = {col.get("coluna") for col in parsed}
    faltando = _PRECATORIO_EXPECTED_COLUMNS - colunas_retornadas
    assert not faltando, (
        f"consultar_dicionario_dados('precatorio') não retornou: {sorted(faltando)}"
    )


def test_dicionario_should_cite_art_84a_in_each_new_precatorio_field():
    """AC3.3 (parte 1): cada uma das 4 novas colunas cita literalmente 'Art. 84-A' na descricao."""
    from normer.config import DICIONARIO_PATH
    with open(DICIONARIO_PATH, "r", encoding="utf-8") as fh:
        dicionario = json.load(fh)
    by_col = {col.get("coluna"): col for col in dicionario}
    for nome in _PRECATORIO_NEW_COLUMNS:
        entry = by_col.get(nome)
        assert entry is not None, f"coluna {nome} ausente do dicionário"
        assert "Art. 84-A" in entry["descricao"], (
            f"descrição de {nome} não cita literalmente 'Art. 84-A': {entry['descricao']!r}"
        )


def test_dicionario_date_fields_should_cite_paragrafo_4_or_5_for_grandfathering():
    """AC3.3 (parte 2): campos de data citam §4º e/ou §5º (regra de transição Art. 84-A)."""
    from normer.config import DICIONARIO_PATH
    with open(DICIONARIO_PATH, "r", encoding="utf-8") as fh:
        dicionario = json.load(fh)
    by_col = {col.get("coluna"): col for col in dicionario}

    reg_publico = by_col.get("data_registro_publico_cessao")
    assert reg_publico is not None
    assert "§4º" in reg_publico["descricao"] or "§ 4º" in reg_publico["descricao"], (
        f"data_registro_publico_cessao não cita §4º: {reg_publico['descricao']!r}"
    )

    reg_balanco = by_col.get("data_registro_balanco")
    assert reg_balanco is not None
    assert "§5º" in reg_balanco["descricao"] or "§ 5º" in reg_balanco["descricao"], (
        f"data_registro_balanco não cita §5º: {reg_balanco['descricao']!r}"
    )


# === T1 (plan 2026-05-16-fpr-tool-desviesada): primitivas aritméticas neutras ===


def _invoke_aplicar_piso(fpr_atual, piso, justificativa):
    from normer.agent.tools import aplicar_piso_fpr
    return json.loads(aplicar_piso_fpr.invoke({
        "fpr_atual": fpr_atual,
        "piso": piso,
        "justificativa": justificativa,
    }))


def _invoke_aplicar_multiplicador(fpr_atual, multiplicador, justificativa, teto=None):
    from normer.agent.tools import aplicar_multiplicador_fpr
    payload = {
        "fpr_atual": fpr_atual,
        "multiplicador": multiplicador,
        "justificativa": justificativa,
    }
    if teto is not None:
        payload["teto"] = teto
    return json.loads(aplicar_multiplicador_fpr.invoke(payload))


def test_aplicar_piso_fpr_should_raise_to_piso_when_piso_above_atual():
    """AC1.1: piso > fpr_atual eleva para piso."""
    parsed = _invoke_aplicar_piso(75.0, 150.0, "exemplo")
    assert parsed["fpr_antes"] == 75.0
    assert parsed["fpr_depois"] == 150.0


def test_aplicar_piso_fpr_should_not_lower_when_piso_below_atual():
    """AC1.1: piso < fpr_atual é no-op (não rebaixa)."""
    parsed = _invoke_aplicar_piso(1250.0, 150.0, "exemplo")
    assert parsed["fpr_antes"] == 1250.0
    assert parsed["fpr_depois"] == 1250.0


def test_aplicar_piso_fpr_should_include_justificativa_in_output():
    """AC1.4: justificativa repassada literalmente."""
    justif = "Art. 66 — ativo problemático eleva FPR mínimo"
    parsed = _invoke_aplicar_piso(75.0, 150.0, justif)
    assert parsed["justificativa"] == justif


def test_aplicar_multiplicador_fpr_should_multiply_when_no_teto():
    """AC1.1: sem teto, multiplica direto."""
    parsed = _invoke_aplicar_multiplicador(75.0, 1.5, "exemplo")
    assert parsed["fpr_antes"] == 75.0
    assert parsed["fpr_depois"] == 112.5


def test_aplicar_multiplicador_fpr_should_cap_when_resultado_excede_teto():
    """AC1.1: produto excede teto → limita ao teto."""
    parsed = _invoke_aplicar_multiplicador(120.0, 1.5, "exemplo", teto=150.0)
    assert parsed["fpr_antes"] == 120.0
    assert parsed["fpr_depois"] == 150.0


def test_aplicar_multiplicador_fpr_should_preserve_quando_resultado_abaixo_do_teto():
    """AC1.1: produto abaixo do teto → preserva produto integral."""
    parsed = _invoke_aplicar_multiplicador(75.0, 1.5, "exemplo", teto=150.0)
    assert parsed["fpr_antes"] == 75.0
    assert parsed["fpr_depois"] == 112.5


def test_aplicar_multiplicador_fpr_should_include_justificativa_in_output():
    """AC1.4: justificativa repassada literalmente."""
    justif = "Art. 55 — descasamento cambial sem hedge"
    parsed = _invoke_aplicar_multiplicador(75.0, 1.5, justif, teto=150.0)
    assert parsed["justificativa"] == justif


def test_aplicar_multiplicador_fpr_should_be_noop_when_fpr_atual_excede_teto():
    """AC1.1/AC1.2: fpr_atual > teto → no-op com observacao explicativa."""
    parsed = _invoke_aplicar_multiplicador(1250.0, 1.5, "exemplo", teto=150.0)
    assert parsed["fpr_antes"] == 1250.0
    assert parsed["fpr_depois"] == 1250.0
    assert parsed.get("observacao") == "teto inferior ao FPR atual — multiplicador não rebaixa"


def test_aplicar_multiplicador_fpr_should_be_noop_when_fpr_atual_igual_teto():
    """AC1.1/AC1.2: fpr_atual == teto → no-op com observacao explicativa."""
    parsed = _invoke_aplicar_multiplicador(150.0, 1.5, "exemplo", teto=150.0)
    assert parsed["fpr_antes"] == 150.0
    assert parsed["fpr_depois"] == 150.0
    assert parsed.get("observacao") == "teto inferior ao FPR atual — multiplicador não rebaixa"



def test_aplicar_piso_fpr_should_be_noop_when_piso_equals_atual():
    """AC2.1: piso == fpr_atual é no-op (preserva o valor)."""
    parsed = _invoke_aplicar_piso(150.0, 150.0, "exemplo")
    assert parsed["fpr_antes"] == 150.0
    assert parsed["fpr_depois"] == 150.0


def test_aplicar_multiplicador_fpr_should_be_noop_when_multiplicador_is_one():
    """AC2.1: multiplicador == 1.0 é no-op aritmético (preserva o valor)."""
    parsed = _invoke_aplicar_multiplicador(75.0, 1.0, "exemplo")
    assert parsed["fpr_antes"] == 75.0
    assert parsed["fpr_depois"] == 75.0


def test_tools_module_should_not_mention_specific_articles_in_primitive_docstrings():
    """AC2.2: docstrings das primitivas aritméticas devem ser neutras quanto a artigos."""
    from normer.agent.tools import aplicar_piso_fpr, aplicar_multiplicador_fpr

    forbidden = ("Art. 55", "Art. 66", "Art. 84", "Art. 59")
    for primitive in (aplicar_piso_fpr, aplicar_multiplicador_fpr):
        doc = primitive.description or ""
        for token in forbidden:
            assert token not in doc, (
                f"docstring de {primitive.name} cita {token!r}: {doc!r}"
            )
