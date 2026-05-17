"""Tests for normer/batch/csv_loader.py (T3 — Loader de CSV)."""
from __future__ import annotations

import io

import pytest

from normer.batch.csv_loader import LoadError, parse_csv
from normer.batch.models import BatchRow


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _csv_bytes(text: str, encoding: str = "utf-8") -> bytes:
    return text.encode(encoding)


def _csv_filelike(text: str, encoding: str = "utf-8") -> io.BytesIO:
    return io.BytesIO(text.encode(encoding))


# ---------------------------------------------------------------------------
# T3-1: comma delimiter
# ---------------------------------------------------------------------------

def test_should_parse_rows_when_comma_delimited():
    raw = "scenario,obs\nrow one,note A\nrow two,note B\n"
    rows, errors = parse_csv(_csv_filelike(raw))

    assert errors == []
    assert len(rows) == 2
    assert rows[0].index == 0
    assert rows[0].scenario == "row one"
    assert rows[1].index == 1
    assert rows[1].scenario == "row two"


# ---------------------------------------------------------------------------
# T3-2: semicolon delimiter
# ---------------------------------------------------------------------------

def test_should_parse_rows_when_semicolon_delimited():
    raw = "scenario;obs\nrow one;note A\nrow two;note B\n"
    rows, errors = parse_csv(_csv_filelike(raw))

    assert errors == []
    assert len(rows) == 2
    assert rows[0].scenario == "row one"
    assert rows[1].scenario == "row two"


# ---------------------------------------------------------------------------
# T3-3: latin-1 encoding with non-ASCII
# ---------------------------------------------------------------------------

def test_should_decode_latin1_bytes_correctly():
    # 'ção' contains bytes invalid in utf-8 when encoded as latin-1
    raw = "scenario,obs\noperação cambial,notas\n"
    data = io.BytesIO(raw.encode("latin-1"))
    rows, errors = parse_csv(data)

    assert errors == []
    assert rows[0].scenario == "operação cambial"


# ---------------------------------------------------------------------------
# T3-4: missing scenario column — LoadError per row, no exception raised
# ---------------------------------------------------------------------------

def test_should_collect_load_errors_when_scenario_column_missing():
    raw = "description,amount\nfoo,100\nbar,200\n"
    rows, errors = parse_csv(_csv_filelike(raw))

    assert rows == []
    assert len(errors) == 2
    for err in errors:
        assert isinstance(err, LoadError)
        assert err.line > 0
        assert "scenario" in err.reason.lower()


# ---------------------------------------------------------------------------
# T3-5: blank lines skipped without error
# ---------------------------------------------------------------------------

def test_should_skip_blank_lines_without_error():
    raw = "scenario,obs\n\nrow one,note\n\nrow two,note\n\n"
    rows, errors = parse_csv(_csv_filelike(raw))

    assert errors == []
    assert len(rows) == 2


# ---------------------------------------------------------------------------
# T3-6: header with leading/trailing spaces
# ---------------------------------------------------------------------------

def test_should_strip_whitespace_from_headers_and_values():
    raw = " scenario , obs \n  value one  ,  note A  \n"
    rows, errors = parse_csv(_csv_filelike(raw))

    assert errors == []
    assert rows[0].scenario == "value one"
    assert rows[0].extra == {"obs": "note A"}


# ---------------------------------------------------------------------------
# T3-7: extra columns preserved in BatchRow.extra
# ---------------------------------------------------------------------------

def test_should_preserve_extra_columns_in_batch_row_extra():
    raw = "scenario,col_a,col_b\nmy scenario,aaa,bbb\n"
    rows, errors = parse_csv(_csv_filelike(raw))

    assert errors == []
    assert rows[0].extra == {"col_a": "aaa", "col_b": "bbb"}


# ---------------------------------------------------------------------------
# T3-8: custom scenario_column name
# ---------------------------------------------------------------------------

def test_should_use_custom_scenario_column_name():
    raw = "descricao,nota\ncenario A,x\n"
    rows, errors = parse_csv(_csv_filelike(raw), scenario_column="descricao")

    assert errors == []
    assert rows[0].scenario == "cenario A"
    assert rows[0].extra == {"nota": "x"}


# ---------------------------------------------------------------------------
# T3-9: empty scenario value produces LoadError
# ---------------------------------------------------------------------------

def test_should_collect_load_error_when_scenario_value_is_empty():
    raw = "scenario,obs\n,note A\n"
    rows, errors = parse_csv(_csv_filelike(raw))

    assert rows == []
    assert len(errors) == 1
    assert errors[0].line == 2  # line 1 = header, line 2 = first data row


# ---------------------------------------------------------------------------
# T3-10: raw bytes input (not a file-like)
# ---------------------------------------------------------------------------

def test_should_accept_raw_bytes_input():
    raw = "scenario\nhello world\n"
    rows, errors = parse_csv(raw.encode("utf-8"))

    assert errors == []
    assert rows[0].scenario == "hello world"


# ---------------------------------------------------------------------------
# T3-11: index is 0-based and independent of blank lines
# ---------------------------------------------------------------------------

def test_should_assign_zero_based_index_to_rows():
    raw = "scenario\n\nfirst\nsecond\n"
    rows, errors = parse_csv(_csv_filelike(raw))

    assert errors == []
    assert rows[0].index == 0
    assert rows[1].index == 1


# ---------------------------------------------------------------------------
# T3-12: LoadError has expected attributes
# ---------------------------------------------------------------------------

def test_load_error_has_line_and_reason():
    raw = "description\nsome value\n"
    _, errors = parse_csv(_csv_filelike(raw))

    assert len(errors) >= 1
    err = errors[0]
    assert hasattr(err, "line")
    assert hasattr(err, "reason")
    assert isinstance(err.line, int)
    assert isinstance(err.reason, str)
