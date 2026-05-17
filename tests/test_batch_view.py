"""Tests for normer/ui/batch_view.py — pure helper results_to_csv_bytes (T7)."""
from __future__ import annotations

import csv
import io
from datetime import datetime

import pytest

import normer.ui.batch_view as batch_view
from normer.batch.models import BatchResult, BatchRow, RowStatus
from normer.ui.batch_view import (
    get_selected_index,
    results_to_csv_bytes,
    results_to_table_rows,
    resolve_table_selection_index,
    set_selected_index,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_result(
    index: int,
    scenario: str,
    status: RowStatus,
    output: str | None = None,
    error: str | None = None,
    duration_s: float | None = None,
    extra: dict | None = None,
) -> BatchResult:
    return BatchResult(
        row=BatchRow(index=index, scenario=scenario, extra=extra or {}),
        status=status,
        output=output,
        error=error,
        started_at=datetime(2026, 1, 1, 12, 0, 0),
        finished_at=datetime(2026, 1, 1, 12, 0, 5),
        duration_s=duration_s,
    )


def _parse_csv_bytes(data: bytes) -> list[dict]:
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    return list(reader)


# ---------------------------------------------------------------------------
# T7-1: Returns bytes
# ---------------------------------------------------------------------------


def test_should_return_bytes_when_called_with_results():
    result = _make_result(0, "cenario", RowStatus.DONE, output="ok", duration_s=1.0)
    out = results_to_csv_bytes([result])
    assert isinstance(out, bytes)


# ---------------------------------------------------------------------------
# T7-2: Contains required header columns
# ---------------------------------------------------------------------------


def test_should_include_required_headers_when_results_given():
    result = _make_result(0, "cenario", RowStatus.DONE, output="ok", duration_s=1.0)
    rows = _parse_csv_bytes(results_to_csv_bytes([result]))
    headers = rows[0].keys()
    for col in ("scenario", "status", "output", "error", "duration_s"):
        assert col in headers, f"missing column: {col}"


# ---------------------------------------------------------------------------
# T7-3: One data row per result
# ---------------------------------------------------------------------------


def test_should_produce_one_row_per_result():
    results = [
        _make_result(0, "cenario A", RowStatus.DONE, output="ok A", duration_s=1.0),
        _make_result(1, "cenario B", RowStatus.FAILED, error="boom", duration_s=2.0),
    ]
    rows = _parse_csv_bytes(results_to_csv_bytes(results))
    assert len(rows) == 2


# ---------------------------------------------------------------------------
# T7-4: Empty list → header only (no crash)
# ---------------------------------------------------------------------------


def test_should_return_header_only_when_no_results():
    data = results_to_csv_bytes([])
    assert isinstance(data, bytes)
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    rows = list(reader)
    assert rows == []


# ---------------------------------------------------------------------------
# T7-5: Extra columns from BatchRow.extra are included
# ---------------------------------------------------------------------------


def test_should_include_extra_columns_from_batch_row():
    result = _make_result(
        0,
        "cenario",
        RowStatus.DONE,
        output="ok",
        duration_s=1.0,
        extra={"cliente": "Banco X", "produto": "CDB"},
    )
    rows = _parse_csv_bytes(results_to_csv_bytes([result]))
    assert "cliente" in rows[0]
    assert "produto" in rows[0]
    assert rows[0]["cliente"] == "Banco X"
    assert rows[0]["produto"] == "CDB"


# ---------------------------------------------------------------------------
# T7-6: Data values are correct
# ---------------------------------------------------------------------------


def test_should_write_correct_values_for_done_result():
    result = _make_result(
        0,
        "meu cenario",
        RowStatus.DONE,
        output="resposta",
        duration_s=3.5,
    )
    rows = _parse_csv_bytes(results_to_csv_bytes([result]))
    assert rows[0]["scenario"] == "meu cenario"
    assert rows[0]["status"] == "DONE"
    assert rows[0]["output"] == "resposta"
    assert rows[0]["error"] == ""
    assert rows[0]["duration_s"] == "3.5"


def test_should_write_correct_values_for_failed_result():
    result = _make_result(
        0,
        "cenario falho",
        RowStatus.FAILED,
        error="timeout",
        duration_s=None,
    )
    rows = _parse_csv_bytes(results_to_csv_bytes([result]))
    assert rows[0]["status"] == "FAILED"
    assert rows[0]["output"] == ""
    assert rows[0]["error"] == "timeout"
    assert rows[0]["duration_s"] == ""


# ---------------------------------------------------------------------------
# T1: results_to_table_rows — pure helper for results table
# ---------------------------------------------------------------------------


def test_should_return_dicts_with_stable_keys_when_called():
    """AC1.1: dict keys index, status, scenario_preview, duration_s, error_preview."""
    result = _make_result(0, "cenario curto", RowStatus.DONE, output="ok", duration_s=1.0)
    rows = results_to_table_rows([result])
    assert len(rows) == 1
    assert set(rows[0].keys()) == {
        "index",
        "status",
        "scenario_preview",
        "duration_s",
        "error_preview",
    }


def test_should_truncate_scenario_preview_to_80_chars():
    """AC1.1: scenario_preview ≤ 80 chars."""
    long_scenario = "x" * 200
    result = _make_result(0, long_scenario, RowStatus.DONE, output="ok", duration_s=1.0)
    rows = results_to_table_rows([result])
    assert len(rows[0]["scenario_preview"]) <= 80


def test_should_set_empty_error_preview_for_done_status():
    """AC1.2: DONE → error_preview is ""."""
    result = _make_result(0, "cenario", RowStatus.DONE, output="ok", duration_s=1.0)
    rows = results_to_table_rows([result])
    assert rows[0]["error_preview"] == ""
    assert rows[0]["status"] == "DONE"


def test_should_include_error_preview_for_failed_status():
    """AC1.2: FAILED → error_preview contains start of error message, ≤ 80 chars."""
    long_error = "Connection timeout: " + ("y" * 200)
    result = _make_result(0, "cenario", RowStatus.FAILED, error=long_error, duration_s=None)
    rows = results_to_table_rows([result])
    assert rows[0]["status"] == "FAILED"
    assert rows[0]["error_preview"] != ""
    assert long_error.startswith(rows[0]["error_preview"])
    assert len(rows[0]["error_preview"]) <= 80


def test_should_preserve_input_order():
    """AC1.3: Output preserves input order."""
    results = [
        _make_result(5, "a", RowStatus.DONE, output="x", duration_s=1.0),
        _make_result(2, "b", RowStatus.FAILED, error="e", duration_s=None),
        _make_result(9, "c", RowStatus.DONE, output="y", duration_s=2.0),
    ]
    rows = results_to_table_rows(results)
    assert [r["index"] for r in rows] == [5, 2, 9]


def test_should_handle_empty_list():
    """AC1.4: Pure function — empty input returns empty list."""
    assert results_to_table_rows([]) == []


# ---------------------------------------------------------------------------
# T1: Direct table selection mapping — pure helper without Streamlit
# ---------------------------------------------------------------------------


def test_should_return_batch_result_index_when_streamlit_selection_payload_is_valid():
    """AC1.1: Streamlit dataframe payload row position maps to original row.index."""
    table_rows = [
        {"index": 10, "status": "DONE"},
        {"index": 25, "status": "FAILED"},
    ]
    payload = {"selection": {"rows": [1]}}

    assert resolve_table_selection_index(table_rows, payload) == 25


def test_should_return_batch_result_index_when_direct_selection_list_is_valid():
    """AC1.1: Direct selected row positions are supported for simple tests/fallbacks."""
    table_rows = [
        {"index": 3, "status": "DONE"},
        {"index": 7, "status": "DONE"},
    ]

    assert resolve_table_selection_index(table_rows, [0]) == 3


def test_should_return_batch_result_index_when_direct_selection_integer_is_valid():
    """AC1.1: A simple integer row position maps to original row.index."""
    table_rows = [
        {"index": 4, "status": "DONE"},
        {"index": 8, "status": "DONE"},
    ]

    assert resolve_table_selection_index(table_rows, 1) == 8


def test_should_return_none_when_table_selection_is_empty():
    """AC1.2: Empty selections return None without exception."""
    table_rows = [{"index": 1, "status": "DONE"}]

    assert resolve_table_selection_index(table_rows, {"selection": {"rows": []}}) is None
    assert resolve_table_selection_index(table_rows, []) is None
    assert resolve_table_selection_index(table_rows, None) is None


def test_should_return_none_when_table_selection_is_invalid_or_out_of_range():
    """AC1.2: Invalid shapes and out-of-range positions return None."""
    table_rows = [{"index": 1, "status": "DONE"}]

    assert resolve_table_selection_index(table_rows, {"selection": {"rows": [9]}}) is None
    assert resolve_table_selection_index(table_rows, {"selection": {"rows": ["x"]}}) is None
    assert resolve_table_selection_index(table_rows, {"selection": {}}) is None
    assert resolve_table_selection_index(table_rows, "0") is None
    assert resolve_table_selection_index([{"status": "DONE"}], 0) is None


def test_should_return_batch_result_index_when_streamlit_selection_object_is_valid():
    """AC1.1: Streamlit event objects with selection.rows are supported."""

    class Selection:
        rows = [1]

    class Event:
        selection = Selection()

    table_rows = [
        {"index": 12, "status": "DONE"},
        {"index": 18, "status": "FAILED"},
    ]

    assert resolve_table_selection_index(table_rows, Event()) == 18


# ---------------------------------------------------------------------------
# T5: Results list uses direct dataframe selection
# ---------------------------------------------------------------------------


def test_should_select_result_when_dataframe_selection_event_has_row(monkeypatch):
    """AC5.1/AC5.2: row selection event stores the selected BatchResult index."""
    results = [
        _make_result(3, "cenario A", RowStatus.DONE, output="ok", duration_s=1.0),
        _make_result(9, "cenario B", RowStatus.DONE, output="ok", duration_s=2.0),
    ]

    class RerunCalled(Exception):
        pass

    class FakeStreamlit:
        session_state: dict = {}
        dataframe_kwargs: dict = {}

        def markdown(self, text: str) -> None:
            pass

        def dataframe(self, rows: list[dict], **kwargs: object) -> dict:
            self.dataframe_kwargs = kwargs
            return {"selection": {"rows": [1]}}

        def rerun(self) -> None:
            raise RerunCalled()

    fake_st = FakeStreamlit()
    monkeypatch.setattr(batch_view, "st", fake_st)

    with pytest.raises(RerunCalled):
        batch_view._render_results_list(results)

    assert fake_st.dataframe_kwargs["selection_mode"] == "single-row"
    assert fake_st.dataframe_kwargs["on_select"] == "rerun"
    assert fake_st.dataframe_kwargs["width"] == "stretch"
    assert get_selected_index(fake_st.session_state) == 9


def test_should_keep_csv_download_available_when_results_list_has_no_selection(monkeypatch):
    """AC5.5: CSV download remains on the results list page."""
    result = _make_result(3, "cenario A", RowStatus.DONE, output="ok", duration_s=1.0)
    download_calls: list[dict] = []

    class FakeStreamlit:
        session_state: dict = {}

        def markdown(self, text: str) -> None:
            pass

        def dataframe(self, rows: list[dict], **kwargs: object) -> dict:
            return {"selection": {"rows": []}}

        def download_button(self, **kwargs: object) -> None:
            download_calls.append(kwargs)

    monkeypatch.setattr(batch_view, "st", FakeStreamlit())

    batch_view._render_results_list([result])

    assert len(download_calls) == 1
    assert download_calls[0]["file_name"] == "resultados_lote.csv"


# ---------------------------------------------------------------------------
# T3: Selection state helpers — pure functions over a dict
# ---------------------------------------------------------------------------


def test_should_return_none_when_selected_key_absent():
    """AC3.2: get_selected_index returns None when key is absent."""
    state: dict = {}
    assert get_selected_index(state) is None


def test_should_return_stored_index_when_selected_key_present():
    """AC3.1: get_selected_index reads the "batch_selected_row_index" key."""
    state: dict = {"batch_selected_row_index": 7}
    assert get_selected_index(state) == 7


def test_should_store_index_under_canonical_key():
    """AC3.1: set_selected_index writes to "batch_selected_row_index"."""
    state: dict = {}
    set_selected_index(state, 3)
    assert state == {"batch_selected_row_index": 3}


def test_should_remove_key_when_setting_none():
    """AC3.3: set_selected_index(state, None) removes the key from the dict."""
    state: dict = {"batch_selected_row_index": 2}
    set_selected_index(state, None)
    assert "batch_selected_row_index" not in state


def test_should_be_noop_when_setting_none_on_empty_state():
    """AC3.3: removing an absent key must not raise."""
    state: dict = {}
    set_selected_index(state, None)
    assert state == {}


# ---------------------------------------------------------------------------
# T3: DONE detail renders Markdown through shared rendering helper
# ---------------------------------------------------------------------------


def test_should_render_done_detail_with_shared_agent_markdown_helper(monkeypatch):
    """AC3.1/AC3.3: batch detail delegates agent Markdown rendering to ui.rendering."""
    result = _make_result(
        4,
        "cenario",
        RowStatus.DONE,
        output=[{"type": "text", "text": "# Markdown"}],
        duration_s=1.2,
    )
    markdown_calls: list[str] = []
    agent_markdown_calls: list[object] = []

    class FakeStreamlit:
        session_state: dict = {}

        def markdown(self, text: str) -> None:
            markdown_calls.append(text)

        def code(self, text: str, language: str) -> None:
            pass

        def button(self, label: str) -> bool:
            return False

        def warning(self, text: str) -> None:
            raise AssertionError(text)

        def error(self, text: str) -> None:
            raise AssertionError(text)

    def fake_render_agent_markdown(output: object, markdown_renderer: object) -> str:
        agent_markdown_calls.append(output)
        return "# Markdown"

    monkeypatch.setattr(batch_view, "st", FakeStreamlit())
    monkeypatch.setattr(batch_view, "render_agent_markdown", fake_render_agent_markdown)

    batch_view._render_result_detail([result], selected_idx=4)

    assert any("#4" in call for call in markdown_calls)
    assert any("Cenário original" in call for call in markdown_calls)
    assert any("Duração" in call for call in markdown_calls)
    assert agent_markdown_calls == [result.output]


def test_should_render_failed_detail_with_clear_error(monkeypatch):
    """AC5.3: FAILED detail shows the error and does not render agent Markdown."""
    result = _make_result(
        5,
        "cenario falho",
        RowStatus.FAILED,
        error="timeout ao processar",
        duration_s=None,
    )
    error_calls: list[str] = []
    agent_markdown_calls: list[object] = []

    class FakeStreamlit:
        session_state: dict = {}

        def markdown(self, text: str) -> None:
            pass

        def code(self, text: str, language: str) -> None:
            pass

        def button(self, label: str) -> bool:
            return False

        def warning(self, text: str) -> None:
            raise AssertionError(text)

        def error(self, text: str) -> None:
            error_calls.append(text)

    def fake_render_agent_markdown(output: object, markdown_renderer: object) -> str:
        agent_markdown_calls.append(output)
        return ""

    monkeypatch.setattr(batch_view, "st", FakeStreamlit())
    monkeypatch.setattr(batch_view, "render_agent_markdown", fake_render_agent_markdown)

    batch_view._render_result_detail([result], selected_idx=5)

    assert error_calls == ["Erro: timeout ao processar"]
    assert agent_markdown_calls == []


def test_should_return_to_list_without_clearing_results_snapshot(monkeypatch):
    """AC5.4: back clears only selected index and preserves batch_results_snapshot."""
    result = _make_result(8, "cenario", RowStatus.DONE, output="ok", duration_s=1.0)

    class RerunCalled(Exception):
        pass

    class FakeStreamlit:
        session_state: dict = {
            "batch_selected_row_index": 8,
            "batch_results_snapshot": [result],
        }

        def markdown(self, text: str) -> None:
            pass

        def code(self, text: str, language: str) -> None:
            pass

        def button(self, label: str) -> bool:
            return True

        def warning(self, text: str) -> None:
            raise AssertionError(text)

        def error(self, text: str) -> None:
            raise AssertionError(text)

        def rerun(self) -> None:
            raise RerunCalled()

    fake_st = FakeStreamlit()
    monkeypatch.setattr(batch_view, "st", fake_st)

    with pytest.raises(RerunCalled):
        batch_view._render_result_detail([result], selected_idx=8)

    assert get_selected_index(fake_st.session_state) is None
    assert fake_st.session_state["batch_results_snapshot"] == [result]
