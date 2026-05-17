"""CSV loader for batch processing.

Parses a CSV file-like object (or raw bytes) into BatchRow instances,
collecting per-line LoadError entries instead of raising on bad data.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass

from normer.batch.models import BatchRow


@dataclass
class LoadError:
    line: int
    reason: str


def parse_csv(
    file_like,
    scenario_column: str = "scenario",
) -> tuple[list[BatchRow], list[LoadError]]:
    """Parse a CSV into BatchRows and LoadErrors.

    Args:
        file_like: bytes or a binary file-like object.
        scenario_column: name of the column that holds the scenario text.

    Returns:
        A tuple (rows, errors).  Errors are per-line; they do not abort parsing.
    """
    raw_bytes = file_like if isinstance(file_like, bytes) else file_like.read()

    text = _decode(raw_bytes)
    delimiter = _detect_delimiter(text)

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows: list[BatchRow] = []
    errors: list[LoadError] = []

    headers: list[str] | None = None
    scenario_idx: int | None = None
    row_index = 0  # 0-based, counts only valid data rows written to `rows`
    line_number = 0  # 1-based, counts every physical line including header

    for raw_row in reader:
        line_number += 1

        # Skip truly blank lines
        if all(cell.strip() == "" for cell in raw_row):
            continue

        stripped = [cell.strip() for cell in raw_row]

        if headers is None:
            headers = stripped
            if scenario_column not in headers:
                scenario_idx = None
            else:
                scenario_idx = headers.index(scenario_column)
            continue

        # Data row — header is already consumed
        if scenario_idx is None:
            errors.append(
                LoadError(
                    line=line_number,
                    reason=f"required column '{scenario_column}' not found in header",
                )
            )
            continue

        # Build a dict for this row (pad short rows with empty strings)
        padded = stripped + [""] * max(0, len(headers) - len(stripped))
        row_dict = dict(zip(headers, padded))

        scenario_value = row_dict.get(scenario_column, "").strip()
        if not scenario_value:
            errors.append(
                LoadError(
                    line=line_number,
                    reason="scenario value is empty",
                )
            )
            continue

        extra = {k: v for k, v in row_dict.items() if k != scenario_column}
        rows.append(BatchRow(index=row_index, scenario=scenario_value, extra=extra))
        row_index += 1

    return rows, errors


def _decode(raw: bytes) -> str:
    """Decode bytes as utf-8 with latin-1 fallback."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _detect_delimiter(text: str) -> str:
    """Sniff delimiter from the first few lines; fall back to comma."""
    sample = "\n".join(text.splitlines()[:5])
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        return dialect.delimiter
    except csv.Error:
        return ","
