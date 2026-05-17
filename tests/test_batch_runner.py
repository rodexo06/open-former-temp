"""Tests for normer/batch/runner.py (T5 — BatchRunner assíncrono)."""
from __future__ import annotations

import threading
from typing import Any

import pytest

from normer.batch.models import BatchRow, BatchResult, RowStatus
from normer.batch.runner import BatchRunner, _format_batch_error


# ---------------------------------------------------------------------------
# Helpers / Fakes
# ---------------------------------------------------------------------------


class FakeExecutor:
    """Minimal stand-in for AgentExecutor — no OpenAI, no LangChain."""

    def invoke(self, input_dict: dict, config: dict | None = None) -> dict:
        return {"output": f"result for: {input_dict['input']}"}


class FailingExecutor:
    """Always raises on invoke."""

    def invoke(self, input_dict: dict, config: dict | None = None) -> dict:
        raise RuntimeError("simulated failure")


class GatedExecutor:
    """Blocks on invoke until `gate` is set, then succeeds."""

    def __init__(self, gate: threading.Event) -> None:
        self._gate = gate

    def invoke(self, input_dict: dict, config: dict | None = None) -> dict:
        self._gate.wait()
        return {"output": "gated result"}


def _rows(*scenarios: str) -> list[BatchRow]:
    return [BatchRow(index=i, scenario=s) for i, s in enumerate(scenarios)]


# ---------------------------------------------------------------------------
# T5-1: max_workers > 16 raises ValueError
# ---------------------------------------------------------------------------


def test_should_raise_when_max_workers_exceeds_16():
    with pytest.raises(ValueError, match="max_workers"):
        BatchRunner(executor_factory=FakeExecutor, max_workers=17)


def test_should_accept_max_workers_at_boundary_16():
    # Must not raise
    runner = BatchRunner(executor_factory=FakeExecutor, max_workers=16)
    assert runner is not None


# ---------------------------------------------------------------------------
# T5-2: all submitted rows produce results
# ---------------------------------------------------------------------------


def test_should_yield_all_results_for_submitted_rows():
    runner = BatchRunner(executor_factory=FakeExecutor)
    rows = _rows("scenario A", "scenario B", "scenario C")
    runner.submit(rows)

    results = list(runner.iter_results())

    assert len(results) == 3
    row_indexes = {r.row.index for r in results}
    assert row_indexes == {0, 1, 2}


def test_should_format_rate_limit_errors_with_actionable_message():
    err = RuntimeError("429 Too Many Requests")

    message = _format_batch_error(err, max_workers=4)

    assert "limite/quota/permissão do modelo" in message.lower()
    assert "429" in message
    assert "4" in message
    assert "gpt-5.4-mini" in message


# ---------------------------------------------------------------------------
# T5-3: successful rows have status DONE and non-None output
# ---------------------------------------------------------------------------


def test_should_set_done_status_on_success():
    runner = BatchRunner(executor_factory=FakeExecutor)
    rows = _rows("scenario X")
    runner.submit(rows)

    results = list(runner.iter_results())

    assert results[0].status is RowStatus.DONE
    assert "result for: scenario X" in results[0].output
    assert results[0].error is None


# ---------------------------------------------------------------------------
# T5-4: exception in one row produces FAILED without stopping others
# ---------------------------------------------------------------------------


def test_should_mark_failed_on_exception_without_stopping_others():
    call_count = 0

    class PartiallyFailingExecutor:
        def invoke(self, input_dict: dict, config: dict | None = None) -> dict:
            nonlocal call_count
            call_count += 1
            if input_dict["input"] == "bad":
                raise ValueError("intentional error")
            return {"output": "ok"}

    runner = BatchRunner(executor_factory=PartiallyFailingExecutor)
    rows = _rows("good", "bad", "also good")
    runner.submit(rows)

    results = list(runner.iter_results())

    statuses = {r.row.scenario: r.status for r in results}
    assert statuses["good"] is RowStatus.DONE
    assert statuses["bad"] is RowStatus.FAILED
    assert statuses["also good"] is RowStatus.DONE

    bad_result = next(r for r in results if r.row.scenario == "bad")
    assert "intentional error" in bad_result.error
    assert call_count == 3  # all rows were attempted


# ---------------------------------------------------------------------------
# T5-5: metrics counts are correct
# ---------------------------------------------------------------------------


def test_should_report_correct_metrics_after_completion():
    class MixedExecutor:
        def invoke(self, input_dict: dict, config: dict | None = None) -> dict:
            if input_dict["input"] == "fail me":
                raise RuntimeError("boom")
            return {"output": "ok"}

    runner = BatchRunner(executor_factory=MixedExecutor)
    rows = _rows("ok1", "fail me", "ok2")
    runner.submit(rows)
    list(runner.iter_results())  # drain

    m = runner.metrics()
    assert m.total == 3
    assert m.done == 2
    assert m.failed == 1
    assert m.running == 0
    assert m.pending == 0


# ---------------------------------------------------------------------------
# T5-6: duration fields are set on each result
# ---------------------------------------------------------------------------


def test_should_set_timing_fields_on_result():
    runner = BatchRunner(executor_factory=FakeExecutor)
    rows = _rows("timed scenario")
    runner.submit(rows)

    results = list(runner.iter_results())
    r = results[0]

    assert r.started_at is not None
    assert r.finished_at is not None
    assert r.duration_s is not None
    assert r.duration_s >= 0.0
    assert r.finished_at >= r.started_at


# ---------------------------------------------------------------------------
# T5-7: cancel prevents pending rows from running
# ---------------------------------------------------------------------------


def test_should_cancel_pending_rows_without_sleeping():
    gate = threading.Event()  # blocking gate for the slow row
    cancel_ready = threading.Event()  # signals when the slow row has started

    class SlowThenFastExecutor:
        def invoke(self, input_dict: dict, config: dict | None = None) -> dict:
            if input_dict["input"] == "slow":
                cancel_ready.set()  # tell the test we've started
                gate.wait(timeout=5)  # block until gate opened or timeout
                return {"output": "slow done"}
            return {"output": "fast done"}

    runner = BatchRunner(executor_factory=SlowThenFastExecutor, max_workers=1)
    # With max_workers=1: "slow" runs first, "fast1" and "fast2" queue up as pending.
    rows = _rows("slow", "fast1", "fast2")
    runner.submit(rows)

    # Wait until the slow row has actually started before cancelling.
    cancel_ready.wait(timeout=5)
    runner.cancel()

    # Now unblock the slow row so the executor can finish.
    gate.set()

    results = list(runner.iter_results())

    # "slow" may be DONE or FAILED (it ran before cancel); "fast1"/"fast2" must be FAILED.
    by_scenario = {r.row.scenario: r for r in results}
    assert by_scenario["fast1"].status is RowStatus.FAILED
    assert by_scenario["fast2"].status is RowStatus.FAILED
    assert by_scenario["fast1"].error == "cancelled"
    assert by_scenario["fast2"].error == "cancelled"


# ---------------------------------------------------------------------------
# T5-8: iter_results yields BatchResult instances
# ---------------------------------------------------------------------------


def test_should_yield_batch_result_instances():
    runner = BatchRunner(executor_factory=FakeExecutor)
    rows = _rows("a", "b")
    runner.submit(rows)

    for r in runner.iter_results():
        assert isinstance(r, BatchResult)


# ---------------------------------------------------------------------------
# T5-9: executor factory is called once and reused
# ---------------------------------------------------------------------------


def test_should_create_executor_once_from_factory():
    creation_count = 0

    class CountingFactory:
        def __call__(self) -> FakeExecutor:
            nonlocal creation_count
            creation_count += 1
            return FakeExecutor()

    factory = CountingFactory()
    runner = BatchRunner(executor_factory=factory)
    rows = _rows("r1", "r2", "r3")
    runner.submit(rows)
    list(runner.iter_results())

    assert creation_count == 1


# ---------------------------------------------------------------------------
# T5-10: metrics report total/running/pending DURING execution (bug fix)
# ---------------------------------------------------------------------------


def test_should_report_total_and_in_flight_counts_during_execution():
    """Regression: while rows are still running, metrics() must report
    the full submitted total, plus running and pending counts. Previously
    metrics only reflected finished rows, so the UI never knew work was
    in flight and the polling loop stopped immediately."""
    gate = threading.Event()
    started = threading.Event()

    class GatedSignalingExecutor:
        def invoke(self, input_dict: dict, config: dict | None = None) -> dict:
            started.set()
            gate.wait(timeout=5)
            return {"output": "done"}

    runner = BatchRunner(executor_factory=GatedSignalingExecutor, max_workers=1)
    rows = _rows("r0", "r1", "r2")
    runner.submit(rows)

    # Wait until the first row is actually executing.
    assert started.wait(timeout=5)

    m = runner.metrics()
    try:
        assert m.total == 3, "total must reflect ALL submitted rows, not just finished"
        assert m.running == 1, "must count rows currently executing"
        assert m.pending == 2, "must count rows waiting in the queue"
        assert m.done == 0
        assert m.failed == 0
        assert m.progress_ratio == 0.0
    finally:
        # Always drain so the thread pool can shut down cleanly.
        gate.set()
        list(runner.iter_results())

    # After completion, counts collapse to the finished view.
    final = runner.metrics()
    assert final.total == 3
    assert final.done == 3
    assert final.running == 0
    assert final.pending == 0
    assert final.progress_ratio == 1.0
