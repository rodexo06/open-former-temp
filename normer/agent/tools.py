"""Factory das ferramentas do agente.

As tools que dependem do ``vectorstore`` ou ``search_depth`` são definidas
dentro de :func:`build_tools` para capturá-los por closure. As primitivas
aritméticas de FPR (``aplicar_piso_fpr``, ``aplicar_multiplicador_fpr``)
são puras e ficam no nível do módulo. Nomes, docstrings e assinaturas
fazem parte do contrato com o LLM e não devem mudar.
"""
from __future__ import annotations

import json
import re
from typing import List

from langchain_core.tools import BaseTool, tool

from normer.config import DEFAULT_SEARCH_DEPTH, DICIONARIO_PATH


_ARTICLE_CITATION_RE = re.compile(r"Art\.\s*(\d+(?:-[A-Z])?)")
_EXTERNAL_NORM_RE = re.compile(
    r"(?:da\s+Lei|do\s+Decreto|da\s+Resolução\s+n[º°]?\s*(?!229))",
    re.IGNORECASE,
)

_ARTICLE_MENTION_RE = re.compile(r"\bArt\.\s*(\d+(?:-[A-Z])?)", re.IGNORECASE)

# Cap de injeções por chamada de ``consultar_norma_bacen`` (hybrid retrieval).
_MAX_HYBRID_INJECTIONS = 6

# Limita o nº de citações expandidas por chamada de ``consultar_norma_bacen``
# para evitar explosão de contexto. Profundidade fixa = 1 hop (não recursivo).
_MAX_CITATION_EXPANSIONS = 10


def _canonical_article(meta_value: str | None) -> str | None:
    """Normaliza o valor de metadata ``artigo`` para a forma canônica ``Art. N``."""
    if not meta_value:
        return None
    match = _ARTICLE_CITATION_RE.search(meta_value)
    return f"Art. {match.group(1)}" if match else None


def _extract_article_citations(text: str, exclude: str | None = None) -> list[str]:
    """Extrai citações ``Art. N`` do texto, preservando ordem e sem duplicatas.

    Ignora ocorrências seguidas (até ~40 caracteres) por marcadores de outra
    norma (``da Lei``, ``do Decreto``, ``da Resolução nº`` ≠ 229) e, opcionalmente,
    o artigo informado em ``exclude`` (auto-referência).
    """
    result: list[str] = []
    for match in _ARTICLE_CITATION_RE.finditer(text):
        tail = text[match.end(): match.end() + 40]
        if _EXTERNAL_NORM_RE.search(tail):
            continue
        canonical = f"Art. {match.group(1)}"
        if exclude and canonical == exclude:
            continue
        if canonical not in result:
            result.append(canonical)
    return result


def _extract_article_mentions(query: str) -> list[str]:
    """Extrai menções a artigos (``Art. N`` ou ``Art. N-A``) da query do usuário.

    Case-insensitive; preserva ordem de primeira ocorrência e deduplica.
    Normaliza a saída para a forma canônica ``Art. <numero>``
    (sufixo ``-A`` em maiúscula). Usado pelo hybrid retrieval em
    :func:`consultar_norma_bacen` (T2c).
    """
    result: list[str] = []
    for match in _ARTICLE_MENTION_RE.finditer(query):
        canonical = f"Art. {match.group(1).upper()}"
        if canonical not in result:
            result.append(canonical)
    return result


@tool
def aplicar_piso_fpr(fpr_atual: float, piso: float, justificativa: str) -> str:
    """Eleva ``fpr_atual`` para ``piso`` quando ``piso > fpr_atual``; caso contrário no-op.

    Operação puramente aritmética: ``fpr_depois = max(fpr_atual, piso)``. Nunca
    rebaixa: se ``piso <= fpr_atual``, o valor de entrada é preservado.

    Input:
      - ``fpr_atual``: FPR corrente (percentual).
      - ``piso``: piso a ser aplicado (percentual).
      - ``justificativa``: texto repassado literalmente no JSON de saída,
        sem reescrita.

    Output: JSON com ``{"operacao", "fpr_antes", "fpr_depois", "justificativa"}``.
    """
    fpr_depois = max(fpr_atual, piso)
    resultado = {
        "operacao": "aplicar_piso_fpr",
        "fpr_antes": fpr_atual,
        "fpr_depois": fpr_depois,
        "justificativa": justificativa,
    }
    return json.dumps(resultado, ensure_ascii=False, indent=2)


@tool
def aplicar_multiplicador_fpr(
    fpr_atual: float,
    multiplicador: float,
    justificativa: str,
    teto: float | None = None,
) -> str:
    """Multiplica ``fpr_atual`` por ``multiplicador``, opcionalmente limitado a ``teto``.

    Operação puramente aritmética:

    - Sem ``teto``: ``fpr_depois = fpr_atual * multiplicador``.
    - Com ``teto`` e ``fpr_atual < teto``: ``fpr_depois = min(fpr_atual * multiplicador, teto)``.
    - Com ``teto`` e ``fpr_atual >= teto``: **no-op** — ``fpr_depois = fpr_atual``
      e o JSON inclui ``"observacao": "teto inferior ao FPR atual — multiplicador
      não rebaixa"``. Garantia genérica de que um multiplicador com teto nunca
      rebaixa um valor de entrada que já excede esse teto.

    Input:
      - ``fpr_atual``: FPR corrente (percentual).
      - ``multiplicador``: fator multiplicativo (ex.: ``1.5``).
      - ``justificativa``: texto repassado literalmente no JSON de saída,
        sem reescrita.
      - ``teto``: limite superior opcional (percentual).

    Output: JSON com ``{"operacao", "fpr_antes", "fpr_depois", "justificativa"}``
    e, no caso no-op, campo adicional ``"observacao"``.
    """
    resultado = {
        "operacao": "aplicar_multiplicador_fpr",
        "fpr_antes": fpr_atual,
        "justificativa": justificativa,
    }
    if teto is not None and fpr_atual >= teto:
        resultado["fpr_depois"] = fpr_atual
        resultado["observacao"] = (
            "teto inferior ao FPR atual — multiplicador não rebaixa"
        )
    else:
        produto = fpr_atual * multiplicador
        resultado["fpr_depois"] = min(produto, teto) if teto is not None else produto
    return json.dumps(resultado, ensure_ascii=False, indent=2)


def build_tools(vectorstore, search_depth: int = DEFAULT_SEARCH_DEPTH) -> List[BaseTool]:
    """Constrói a lista de tools usadas pelo agente."""

    def _fetch_full_article(numero: str) -> str | None:
        """Retorna o texto completo de ``numero`` (ex.: ``"Art. 59"``) ou ``None``.

        Reaproveitado por :func:`buscar_artigo` e pela expansão de citações em
        :func:`consultar_norma_bacen`.

        Implementação: varredura determinística do docstore (``vectorstore.docstore._dict``)
        filtrando por ``metadata.artigo`` com ``startswith(numero)``. Substitui o
        antigo ``similarity_search(k=50)`` + pós-filtro, que falhava para artigos
        cujo chunk canônico ficava fora dos 50 vizinhos semânticos mais próximos
        da query sintética ``"Artigo N"`` (bug reproduzido para Art. 25).
        Preserva a normalização ``startswith`` herdada do caminho anterior.
        """
        docstore_dict = getattr(getattr(vectorstore, "docstore", None), "_dict", None)
        if docstore_dict is not None:
            candidates = list(docstore_dict.values())
        else:
            # Fallback para dummies de teste sem docstore real.
            candidates = vectorstore.similarity_search(
                f"Artigo {numero}", k=50, filter=None,
            )
        artigo_docs = [
            doc for doc in candidates
            if doc.metadata.get("artigo", "").startswith(numero)
        ]
        if not artigo_docs:
            return None
        body = ""
        for doc in artigo_docs:
            body += doc.page_content + "\n\n"
        return body

    @tool
    def consultar_norma_bacen(query: str, k: int = search_depth) -> str:
        """
        Executa uma busca por similaridade nas normas do BACEN referentes ao FPR (Fator de Ponderação de Risco).
        Input:
          - query: Uma string de busca semântica (ex: 'FPR para empresas de varejo com garantia').
          - k: Número de trechos a retornar (padrão configurável).
        Output: Retorna os trechos mais relevantes da norma com metadados de fonte.

        Expansão de citações cruzadas: após recuperar os trechos, a tool extrai
        citações ``Art. N`` do corpo de cada trecho e anexa automaticamente o
        texto integral de até ``_MAX_CITATION_EXPANSIONS`` artigos citados
        (profundidade 1, não recursivo). Citações não encontradas no índice
        geram o marcador ``[CITAÇÃO NÃO RESOLVIDA: Art. N]``.

        Para perguntas envolvendo contrapartes soberanas (governos centrais,
        bancos centrais, entes públicos com porte 'Soberano'), formule queries
        que mencionem explicitamente 'soberano', 'governo central' ou
        'jurisdição' para garantir a recuperação do capítulo correspondente da
        norma.
        """
        retriever = vectorstore.as_retriever(
            search_type="mmr",
            search_kwargs={"k": k, "fetch_k": k * 3, "lambda_mult": 0.5},
        )
        docs = retriever.invoke(query)

        resultado = []
        present_articles: set[str] = set()
        for doc in docs:
            metadata = doc.metadata
            fonte_info = []
            if metadata.get("artigo"):
                fonte_info.append(metadata["artigo"])
            if metadata.get("capitulo"):
                fonte_info.append(metadata["capitulo"])
            if metadata.get("titulo"):
                fonte_info.append(metadata["titulo"])

            fonte_str = " | ".join(fonte_info) if fonte_info else "Norma BACEN"
            resultado.append(f"--- Fonte: {fonte_str} ---\n{doc.page_content}")

            canonical = _canonical_article(metadata.get("artigo"))
            if canonical:
                present_articles.add(canonical)

        boost_targets: list[str] = []
        for art in _extract_article_mentions(query):
            if art not in boost_targets:
                boost_targets.append(art)

        injected: list[str] = []
        for art in boost_targets:
            if len(injected) >= _MAX_HYBRID_INJECTIONS:
                break
            if art in present_articles:
                continue
            body = _fetch_full_article(art)
            if body is None:
                continue
            injected.append(
                f"--- Fonte: {art} | [injetado por hybrid retrieval] ---\n"
                f"{body.rstrip()}"
            )
            present_articles.add(art)

        resultado = injected + resultado

        # Profundidade fixa = 1: coleta citações apenas dos docs originais.
        citations: list[str] = []
        for doc in docs:
            own = _canonical_article(doc.metadata.get("artigo"))
            for cit in _extract_article_citations(doc.page_content, exclude=own):
                if cit in present_articles or cit in citations:
                    continue
                citations.append(cit)
                if len(citations) >= _MAX_CITATION_EXPANSIONS:
                    break
            if len(citations) >= _MAX_CITATION_EXPANSIONS:
                break

        for cit in citations:
            body = _fetch_full_article(cit)
            if body is None:
                resultado.append(f"[CITAÇÃO NÃO RESOLVIDA: {cit}]")
            else:
                resultado.append(f"--- Artigo citado: {cit} ---\n{body.rstrip()}")

        return "\n\n".join(resultado)

    @tool
    def buscar_artigo(numero_artigo: str) -> str:
        """
        Busca o texto completo de um artigo específico da norma BACEN.
        Input: Número do artigo (ex: 'Art. 50', '50', 'Artigo 50').
        Output: Retorna o texto completo do artigo solicitado.
        """
        numero_artigo = numero_artigo.strip()
        if not numero_artigo.startswith("Art."):
            match = re.search(r"(\d+)", numero_artigo)
            if match:
                numero_artigo = f"Art. {match.group(1)}"

        body = _fetch_full_article(numero_artigo)
        if body is None:
            return f"Artigo {numero_artigo} não encontrado na norma."

        return f"=== {numero_artigo} (Texto Completo) ===\n\n" + body

    @tool
    def consultar_dicionario_dados(filtro: str = "") -> str:
        """
        Acessa o esquema do Dicionário de Dados corporativo (tabelas: operacao_credito,
        contraparte, garantia).
        Input: String opcional de filtro para buscar colunas específicas.
               Múltiplos termos podem ser separados por vírgula (busca OR).
               O filtro casa contra os campos `tabela`, `coluna` e `descricao`.
        Output: JSON com as definições das colunas disponíveis (tabela, coluna, descricao, tipo).
        """
        with open(DICIONARIO_PATH, "r", encoding="utf-8") as fh:
            dicionario = json.load(fh)

        if filtro:
            termos = [t.strip().lower() for t in filtro.split(",") if t.strip()]
            filtrado = []
            for coluna in dicionario:
                haystack = (
                    f"{coluna.get('tabela', '')} "
                    f"{coluna.get('coluna', '')} "
                    f"{coluna.get('descricao', '')}"
                ).lower()
                for termo in termos:
                    if termo in haystack:
                        if coluna not in filtrado:
                            filtrado.append(coluna)
                        break

            return (
                json.dumps(filtrado, ensure_ascii=False, indent=2)
                if filtrado
                else "Nenhuma coluna encontrada para o(s) filtro(s)."
            )

        return json.dumps(dicionario, ensure_ascii=False, indent=2)

    return [
        consultar_norma_bacen,
        buscar_artigo,
        consultar_dicionario_dados,
        aplicar_piso_fpr,
        aplicar_multiplicador_fpr,
    ]
