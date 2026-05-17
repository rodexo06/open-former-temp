"""Tests for normer.batch.models domain dataclasses.

Deterministic, no network calls, no Streamlit/LangChain imports.
"""
from datetime import datetime, timezone

import pytest

from normer.batch.models import BatchMetrics, BatchResult, BatchRow, RowStatus


# ---------------------------------------------------------------------------
# RowStatus
# ---------------------------------------------------------------------------


def test_should_define_all_four_row_statuses():
    assert RowStatus.PENDING
    assert RowStatus.RUNNING
    assert RowStatus.DONE
    assert RowStatus.FAILED


# ---------------------------------------------------------------------------
# BatchRow
# ---------------------------------------------------------------------------


def test_should_create_batch_row_with_required_fields():
    row = BatchRow(index=0, scenario="test scenario", extra={})

    assert row.index == 0
    assert row.scenario == "test scenario"
    assert row.extra == {}


def test_should_store_extra_columns_in_batch_row():
    row = BatchRow(index=1, scenario="s", extra={"col_a": "v1", "col_b": "v2"})

    assert row.extra["col_a"] == "v1"
    assert row.extra["col_b"] == "v2"


# ---------------------------------------------------------------------------
# BatchResult
# ---------------------------------------------------------------------------


def test_should_create_batch_result_with_none_optional_fields():
    row = BatchRow(index=0, scenario="s", extra={})
    result = BatchResult(
        row=row,
        status=RowStatus.PENDING,
        output=None,
        error=None,
        started_at=None,
        finished_at=None,
        duration_s=None,
    )

    assert result.row is row
    assert result.status == RowStatus.PENDING
    assert result.output is None
    assert result.error is None
    assert result.started_at is None
    assert result.finished_at is None
    assert result.duration_s is None


def test_should_store_output_and_duration_when_done():
    row = BatchRow(index=2, scenario="s", extra={})
    started = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    finished = datetime(2026, 1, 1, 12, 0, 3, tzinfo=timezone.utc)
    result = BatchResult(
        row=row,
        status=RowStatus.DONE,
        output="FPR: 100%",
        error=None,
        started_at=started,
        finished_at=finished,
        duration_s=3.0,
    )

    assert result.status == RowStatus.DONE
    assert result.output == "FPR: 100%"
    assert result.duration_s == 3.0


def test_should_store_error_when_failed():
    row = BatchRow(index=3, scenario="s", extra={})
    result = BatchResult(
        row=row,
        status=RowStatus.FAILED,
        output=None,
        error="timeout",
        started_at=None,
        finished_at=None,
        duration_s=None,
    )

    assert result.status == RowStatus.FAILED
    assert result.error == "timeout"


# ---------------------------------------------------------------------------
# BatchMetrics — construction
# ---------------------------------------------------------------------------


def _make_result(status: RowStatus, duration_s: float | None = None) -> BatchResult:
    row = BatchRow(index=0, scenario="s", extra={})
    return BatchResult(
        row=row,
        status=status,
        output=None,
        error=None,
        started_at=None,
        finished_at=None,
        duration_s=duration_s,
    )


def test_should_return_zero_totals_when_results_list_is_empty():
    metrics = BatchMetrics([])

    assert metrics.total == 0
    assert metrics.done == 0
    assert metrics.failed == 0
    assert metrics.running == 0
    assert metrics.pending == 0


def test_should_return_zero_avg_duration_when_no_done_results():
    metrics = BatchMetrics([_make_result(RowStatus.PENDING)])

    assert metrics.avg_duration_s == 0.0


def test_should_return_zero_progress_ratio_when_total_is_zero():
    metrics = BatchMetrics([])

    assert metrics.progress_ratio == 0.0


def test_should_count_each_status_correctly():
    results = [
        _make_result(RowStatus.PENDING),
        _make_result(RowStatus.RUNNING),
        _make_result(RowStatus.RUNNING),
        _make_result(RowStatus.DONE, duration_s=2.0),
        _make_result(RowStatus.DONE, duration_s=4.0),
        _make_result(RowStatus.FAILED),
    ]
    metrics = BatchMetrics(results)

    assert metrics.total == 6
    assert metrics.pending == 1
    assert metrics.running == 2
    assert metrics.done == 2
    assert metrics.failed == 1


def test_should_compute_avg_duration_from_done_results_only():
    results = [
        _make_result(RowStatus.DONE, duration_s=2.0),
        _make_result(RowStatus.DONE, duration_s=4.0),
        _make_result(RowStatus.FAILED),  # no duration — must not affect avg
    ]
    metrics = BatchMetrics(results)

    assert metrics.avg_duration_s == pytest.approx(3.0)


def test_should_compute_progress_ratio_as_done_plus_failed_over_total():
    results = [
        _make_result(RowStatus.DONE, duration_s=1.0),
        _make_result(RowStatus.FAILED),
        _make_result(RowStatus.PENDING),
        _make_result(RowStatus.RUNNING),
    ]
    metrics = BatchMetrics(results)

    # (done=1 + failed=1) / total=4 = 0.5
    assert metrics.progress_ratio == pytest.approx(0.5)


def test_should_return_one_progress_ratio_when_all_done():
    results = [
        _make_result(RowStatus.DONE, duration_s=1.0),
        _make_result(RowStatus.DONE, duration_s=2.0),
    ]
    metrics = BatchMetrics(results)

    assert metrics.progress_ratio == pytest.approx(1.0)


def test_should_not_mutate_when_results_list_changes_after_construction():
    """BatchMetrics must snapshot at construction time."""
    results = [_make_result(RowStatus.DONE, duration_s=1.0)]
    metrics = BatchMetrics(results)

    results.append(_make_result(RowStatus.DONE, duration_s=2.0))

    assert metrics.total == 1
