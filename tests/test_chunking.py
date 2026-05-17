import re

from normer.rag.chunking import split_by_normative_structure


SAMPLE = """RESOLUÇÃO TESTE PARA VALIDAR O PREÂMBULO DA NORMA

TÍTULO I

CAPÍTULO I

Seção I

Art. 1º Esta resolução dispõe sobre os critérios de FPR.
Texto adicional do artigo um para garantir tamanho mínimo do chunk processável.

Art. 2º Define-se Fator de Ponderação de Risco como a métrica regulamentar.
§ 1º O cálculo deve considerar a exposição da operação.
I - o saldo contábil deve ser considerado na apuração;
II - a garantia deve ser avaliada conforme a norma.
§ 2º A instituição deve manter evidência dos critérios aplicados.

CAPÍTULO II

Art. 3º Disposições gerais aplicáveis às operações de varejo.
Texto continuado do art 3 com volume suficiente para ser preservado pelo chunker.
"""


def test_chunks_have_expected_metadata_keys():
    docs = split_by_normative_structure(SAMPLE)
    assert docs, "esperava ao menos um documento"
    for doc in docs:
        assert set(doc.metadata.keys()) == {"titulo", "capitulo", "secao", "artigo", "fonte"}
        assert doc.metadata["fonte"] in {"norma_bacen", "anexo"}


def test_one_document_per_article():
    docs = split_by_normative_structure(SAMPLE)
    article_count = len(re.findall(r"^Art\.", SAMPLE, flags=re.MULTILINE))
    article_docs = [doc for doc in docs if doc.metadata["artigo"]]
    assert len(article_docs) == article_count


def test_metadata_propagates_hierarchy():
    docs = split_by_normative_structure(SAMPLE)
    art2 = next(d for d in docs if d.metadata["artigo"].startswith("Art. 2"))
    assert art2.metadata["titulo"] == "TÍTULO I"
    assert art2.metadata["capitulo"] == "CAPÍTULO I"
    assert art2.metadata["secao"] == "Seção I"

    art3 = next(d for d in docs if d.metadata["artigo"].startswith("Art. 3"))
    assert art3.metadata["capitulo"] == "CAPÍTULO II"
    assert art3.metadata["secao"] == ""


def test_article_text_is_preserved_verbatim():
    docs = split_by_normative_structure(SAMPLE)
    art2 = next(d for d in docs if d.metadata["artigo"].startswith("Art. 2"))
    assert "§ 1º O cálculo deve considerar a exposição da operação." in art2.page_content
    assert "I - o saldo contábil deve ser considerado na apuração;" in art2.page_content
    assert "II - a garantia deve ser avaliada conforme a norma." in art2.page_content
    assert "§ 2º A instituição deve manter evidência dos critérios aplicados." in art2.page_content


def test_no_chunk_exceeds_token_safety_limit():
    long_article = (
        "TÍTULO I\n\n"
        "Art. 1º Caput do artigo longo.\n"
        "§ 1º " + ("conteúdo preservado " * 260) + "\n"
        "§ 2º " + ("outro trecho integral " * 260) + "\n"
        "§ 3º " + ("fundamentação adicional " * 260) + "\n"
    )
    docs = split_by_normative_structure(long_article)
    assert len(docs) > 1
    assert all(len(doc.page_content) <= 8000 for doc in docs)
    assert any("Art. 1º (continuação)" in doc.page_content for doc in docs)


def test_hierarchy_propagates_without_standalone_titulo_chunks():
    docs = split_by_normative_structure(SAMPLE)
    standalone_markers = {"TÍTULO I", "CAPÍTULO I", "CAPÍTULO II", "Seção I"}
    assert all(doc.page_content.strip() not in standalone_markers for doc in docs)


def test_repeated_article_marker_is_grouped():
    text = """TÍTULO I

Art. 3º Redação anterior do artigo.
Art. 3º Redação vigente do mesmo artigo.
§ 1º Complemento do artigo repetido.

Art. 4º Artigo seguinte.
"""
    docs = split_by_normative_structure(text)
    art3_docs = [doc for doc in docs if doc.metadata["artigo"].startswith("Art. 3")]
    assert len(art3_docs) == 1
    assert "Redação anterior do artigo." in art3_docs[0].page_content
    assert "Redação vigente do mesmo artigo." in art3_docs[0].page_content


def test_short_preamble_is_dropped():
    text = "TÍTULO I\n\nArt. 1º curto.\n"
    docs = split_by_normative_structure(text)
    assert len(docs) == 1
    assert docs[0].metadata["artigo"].startswith("Art. 1")
