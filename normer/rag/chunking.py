"""Hierarchical chunking for the BACEN normative text.

Preserves the structural hierarchy (TÍTULO, CAPÍTULO, Seção, Artigo, ANEXO)
and attaches metadata for traceability.
"""
from __future__ import annotations

import re
from typing import List

from langchain_core.documents import Document

_TITULO_RE = re.compile(r"^(TÍTULO [IVXLCDM]+)\s*$", re.MULTILINE)
_CAPITULO_RE = re.compile(r"^(CAPÍTULO [IVXLCDM]+|CAPÍTULO ÚNICO)\s*$", re.MULTILINE)
_SECAO_RE = re.compile(r"^(Seção [IVXLCDM]+)\s*$", re.MULTILINE)
_ARTIGO_RE = re.compile(r"^(Art\.\s+\d+(?:-[A-Z])?(?:[ºª])?)(?:\.)?", re.MULTILINE)
_ANEXO_RE = re.compile(r"^(ANEXO [IVXLCDM]+)", re.MULTILINE)

CHUNKING_STRATEGY_VERSION = "article-v1"

_MIN_CHUNK_CHARS = 100
_MAX_CHUNK_CHARS = 15000
_ARTICLE_SPLIT_THRESHOLD = 20000


def _build_metadata(
    titulo: str,
    capitulo: str,
    secao: str,
    artigo: str,
    fonte: str = "norma_bacen",
) -> dict[str, str]:
    return {
        "titulo": titulo,
        "capitulo": capitulo,
        "secao": secao,
        "artigo": artigo,
        "fonte": fonte,
    }


def _same_article(left: str, right: str) -> bool:
    return left.rstrip(".") == right.rstrip(".")


def _split_at_paragraphs(chunk_text: str) -> list[str]:
    return [segment for segment in re.split(r"(?=\n§\s+)", chunk_text) if segment]


def _split_at_lines(segment: str, max_chars: int) -> list[str]:
    lines = segment.splitlines(keepends=True)
    parts: list[str] = []
    current = ""

    for line in lines:
        if current and len(current) + len(line) > max_chars:
            parts.append(current)
            current = line
        else:
            current += line

    if current:
        parts.append(current)

    return parts


def _split_oversized_segment(segment: str, max_chars: int) -> list[str]:
    if len(segment) <= max_chars:
        return [segment]

    line_parts = _split_at_lines(segment, max_chars)
    if all(len(part) <= max_chars for part in line_parts):
        return line_parts

    sentence_parts: list[str] = []
    for line_part in line_parts:
        if len(line_part) <= max_chars:
            sentence_parts.append(line_part)
            continue

        sentences = re.split(r"(?<=[.;:])\s+", line_part)
        current = ""
        for sentence in sentences:
            if len(sentence) > max_chars:
                if current:
                    sentence_parts.append(current)
                    current = ""
                words = sentence.split(" ")
                word_part = ""
                for word in words:
                    candidate = f"{word_part} {word}".strip() if word_part else word
                    if word_part and len(candidate) > max_chars:
                        sentence_parts.append(word_part)
                        word_part = word
                    else:
                        word_part = candidate
                if word_part:
                    sentence_parts.append(word_part)
                continue
            candidate = f"{current} {sentence}".strip() if current else sentence
            if current and len(candidate) > max_chars:
                sentence_parts.append(current)
                current = sentence
            else:
                current = candidate
        if current:
            sentence_parts.append(current)

    return sentence_parts


def _pack_segments(segments: list[str], max_chars: int) -> list[str]:
    parts: list[str] = []
    current = ""

    for segment in segments:
        safe_segments = _split_oversized_segment(segment, max_chars)
        for safe_segment in safe_segments:
            candidate = current + safe_segment if current else safe_segment
            if current and len(candidate) > max_chars:
                parts.append(current)
                current = safe_segment
            else:
                current = candidate

    if current:
        parts.append(current)

    return parts


def _documents_from_chunk(chunk_text: str, metadata: dict[str, str]) -> list[Document]:
    chunk_text = chunk_text.strip()
    if not chunk_text:
        return []
    if not metadata.get("artigo") and len(chunk_text) < _MIN_CHUNK_CHARS:
        return []
    if len(chunk_text) <= _ARTICLE_SPLIT_THRESHOLD:
        return [Document(page_content=chunk_text, metadata=dict(metadata))]

    max_body_chars = _ARTICLE_SPLIT_THRESHOLD
    artigo = metadata.get("artigo", "")
    prefix = f"{artigo} (continuação)\n" if artigo else ""
    if prefix:
        max_body_chars = _MAX_CHUNK_CHARS - len(prefix)

    segments = _split_at_paragraphs(chunk_text)
    parts = _pack_segments(segments, max_body_chars)

    documents: list[Document] = []
    for part_index, part in enumerate(parts):
        page_content = part.strip()
        if part_index > 0 and prefix:
            page_content = f"{prefix}{page_content}"
        documents.append(Document(page_content=page_content, metadata=dict(metadata)))

    return documents


def split_by_normative_structure(text: str) -> List[Document]:
    """Divide o texto normativo preservando a hierarquia estrutural."""
    markers: list[tuple[str, int, str]] = []
    for match in _TITULO_RE.finditer(text):
        markers.append(("TITULO", match.start(), match.group(1)))
    for match in _CAPITULO_RE.finditer(text):
        markers.append(("CAPITULO", match.start(), match.group(1)))
    for match in _SECAO_RE.finditer(text):
        markers.append(("SECAO", match.start(), match.group(1)))
    for match in _ARTIGO_RE.finditer(text):
        markers.append(("ARTIGO", match.start(), match.group(1)))
    for match in _ANEXO_RE.finditer(text):
        markers.append(("ANEXO", match.start(), match.group(1)))

    markers.sort(key=lambda item: item[1])

    documents: list[Document] = []
    current_titulo = ""
    current_capitulo = ""
    current_secao = ""

    article_positions = [pos for marker_type, pos, _ in markers if marker_type == "ARTIGO"]
    if article_positions:
        preamble_text = text[:article_positions[0]]
        preamble_metadata = _build_metadata("", "", "", "")
        documents.extend(_documents_from_chunk(preamble_text, preamble_metadata))

    open_start: int | None = None
    open_metadata: dict[str, str] | None = None
    open_kind = ""
    open_artigo = ""

    def flush_open(end: int) -> None:
        nonlocal open_start, open_metadata, open_kind, open_artigo
        if open_start is not None and open_metadata is not None:
            documents.extend(_documents_from_chunk(text[open_start:end], open_metadata))
        open_start = None
        open_metadata = None
        open_kind = ""
        open_artigo = ""

    for marker_type, pos, marker_text in markers:
        if marker_type == "TITULO":
            flush_open(pos)
            current_titulo = marker_text
            current_capitulo = ""
            current_secao = ""
        elif marker_type == "CAPITULO":
            flush_open(pos)
            current_capitulo = marker_text
            current_secao = ""
        elif marker_type == "SECAO":
            flush_open(pos)
            current_secao = marker_text
        elif marker_type == "ARTIGO":
            if open_kind == "ARTIGO" and _same_article(open_artigo, marker_text):
                continue
            flush_open(pos)
            open_start = pos
            open_kind = "ARTIGO"
            open_artigo = marker_text
            open_metadata = _build_metadata(
                current_titulo,
                current_capitulo,
                current_secao,
                marker_text,
            )
        elif marker_type == "ANEXO":
            flush_open(pos)
            current_titulo = marker_text
            current_capitulo = ""
            current_secao = ""
            open_start = pos
            open_kind = "ANEXO"
            open_metadata = _build_metadata(
                current_titulo,
                current_capitulo,
                current_secao,
                "",
                fonte="anexo",
            )

    flush_open(len(text))

    return documents
