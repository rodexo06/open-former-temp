from normer.ui.rendering import (
    EMPTY_OUTPUT_PLACEHOLDER,
    normalize_agent_output,
    render_agent_markdown,
)


def test_string_output_passthrough():
    assert normalize_agent_output("ola mundo") == "ola mundo"


def test_list_of_text_blocks():
    blocks = [{"type": "text", "text": "linha1"}, {"type": "text", "text": "linha2"}]
    assert normalize_agent_output(blocks) == "linha1\nlinha2"


def test_should_extract_markdown_text_from_gemini_blocks_without_metadata():
    blocks = [
        {
            "type": "text",
            "text": "### 1. Diagnostico\n\n- item aprovado",
            "extras": {"signature": "gemini-signature-123"},
        }
    ]
    rendered: list[str] = []

    output_text = render_agent_markdown(blocks, rendered.append)

    assert output_text == "### 1. Diagnostico\n\n- item aprovado"
    assert rendered == ["### 1. Diagnostico\n\n- item aprovado"]
    assert "###" in output_text
    assert "- item" in output_text
    assert "extras" not in output_text
    assert "signature" not in output_text
    assert "gemini-signature-123" not in output_text
    assert "type" not in output_text
    assert "text" not in output_text


def test_should_extract_markdown_text_from_stringified_gemini_blocks_without_metadata():
    raw_output = str(
        [
            {
                "type": "text",
                "text": "### 1. Diagnostico\n\n- item aprovado",
                "extras": {"signature": "gemini-signature-123"},
            }
        ]
    )

    output_text = normalize_agent_output(raw_output)

    assert "### 1. Diagnostico" in output_text
    assert "- item aprovado" in output_text
    assert "[" not in output_text
    assert "]" not in output_text
    assert "{" not in output_text
    assert "}" not in output_text
    assert "extras" not in output_text
    assert "signature" not in output_text
    assert "gemini-signature-123" not in output_text
    assert "type" not in output_text
    assert "text" not in output_text


def test_list_with_content_key():
    blocks = [{"content": "abc"}]
    assert normalize_agent_output(blocks) == "abc"


def test_list_with_plain_strings():
    assert normalize_agent_output(["a", "b"]) == "a\nb"


def test_dict_with_text_key():
    assert normalize_agent_output({"text": "ok"}) == "ok"


def test_dict_with_content_key():
    assert normalize_agent_output({"content": "xyz"}) == "xyz"


def test_empty_returns_placeholder():
    assert normalize_agent_output("") == EMPTY_OUTPUT_PLACEHOLDER
    assert normalize_agent_output([]) == EMPTY_OUTPUT_PLACEHOLDER
    assert normalize_agent_output(None) == EMPTY_OUTPUT_PLACEHOLDER


def test_render_agent_markdown_should_normalize_output_before_rendering():
    rendered: list[str] = []

    output_text = render_agent_markdown(
        [{"type": "text", "text": "# Resultado"}, {"content": "- item"}],
        rendered.append,
    )

    assert output_text == "# Resultado\n- item"
    assert rendered == ["# Resultado\n- item"]
