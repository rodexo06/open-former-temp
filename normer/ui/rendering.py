"""Normalização da resposta do agente para exibição na UI.

O modelo pode retornar a saída como string, lista de blocos ou dict, e a
camada de UI precisa de uma string única.
"""
from __future__ import annotations

import ast
from collections.abc import Callable
from typing import Any

EMPTY_OUTPUT_PLACEHOLDER = (
    "_O agente não retornou conteúdo textual. Verifique a trilha de raciocínio abaixo._"
)


def _extract_textual_block(block: dict[str, Any]) -> str | None:
    if "text" in block:
        return str(block["text"])
    if "content" in block:
        return str(block["content"])
    return None


def _looks_like_stringified_block_payload(raw_output: str) -> bool:
    stripped = raw_output.strip()
    has_collection_shape = (
        (stripped.startswith("[") and stripped.endswith("]"))
        or (stripped.startswith("{") and stripped.endswith("}"))
    )
    if not has_collection_shape:
        return False

    return any(
        key in stripped
        for key in ("'text'", '"text"', "'content'", '"content"')
    )


def _contains_textual_block(parsed_output: Any) -> bool:
    if isinstance(parsed_output, dict):
        return _extract_textual_block(parsed_output) is not None
    if isinstance(parsed_output, list):
        return any(
            isinstance(block, dict) and _extract_textual_block(block) is not None
            for block in parsed_output
        )
    return False


def _parse_stringified_block_payload(raw_output: str) -> list[Any] | dict[str, Any] | None:
    if not _looks_like_stringified_block_payload(raw_output):
        return None

    try:
        parsed_output = ast.literal_eval(raw_output.strip())
    except (MemoryError, SyntaxError, TypeError, ValueError):
        return None

    if _contains_textual_block(parsed_output):
        return parsed_output
    return None


def normalize_agent_output(raw_output: Any) -> str:
    """Converte ``raw_output`` em uma string Markdown segura para exibir."""
    if isinstance(raw_output, str):
        parsed_output = _parse_stringified_block_payload(raw_output)
        if parsed_output is not None:
            return normalize_agent_output(parsed_output)
        output_text = raw_output
    elif isinstance(raw_output, list):
        parts: list[str] = []
        for block in raw_output:
            if isinstance(block, dict):
                text = _extract_textual_block(block)
                if text is not None:
                    parts.append(text)
            elif isinstance(block, str):
                parts.append(block)
        output_text = "\n".join(p for p in parts if p)
    elif isinstance(raw_output, dict):
        output_text = (
            raw_output.get("text")
            or raw_output.get("content")
            or str(raw_output)
        )
    else:
        output_text = str(raw_output) if raw_output is not None else ""

    if not output_text.strip():
        return EMPTY_OUTPUT_PLACEHOLDER
    return output_text


def render_agent_markdown(raw_output: Any, markdown_renderer: Callable[[str], object]) -> str:
    """Normaliza a saída do agente e renderiza como Markdown."""
    output_text = normalize_agent_output(raw_output)
    markdown_renderer(output_text)
    return output_text
