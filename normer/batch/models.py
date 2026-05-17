"""Domain dataclasses for CSV batch processing.

No Streamlit, no LangChain — stdlib only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto


class RowStatus(Enum):
    PENDING = auto()
    RUNNING = auto()
    DONE = auto()
    FAILED = auto()


@dataclass
class BatchRow:
    index: int
    scenario: str
    extra: dict[str, str] = field(default_factory=dict)


@dataclass
class BatchResult:
    row: BatchRow
    status: RowStatus
    output: str | None
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    duration_s: float | None


class BatchMetrics:
    """Computed, read-only metrics snapshot from a list of BatchResult."""

    def __init__(self, results: list[BatchResult]) -> None:
        _results = list(results)
        self._total = len(_results)
        self._done = sum(1 for r in _results if r.status is RowStatus.DONE)
        self._failed = sum(1 for r in _results if r.status is RowStatus.FAILED)
        self._running = sum(1 for r in _results if r.status is RowStatus.RUNNING)
        self._pending = sum(1 for r in _results if r.status is RowStatus.PENDING)

        done_durations = [
            r.duration_s
            for r in _results
            if r.status is RowStatus.DONE and r.duration_s is not None
        ]
        self._avg_duration_s = (
            sum(done_durations) / len(done_durations) if done_durations else 0.0
        )

    @property
    def total(self) -> int:
        return self._total

    @property
    def done(self) -> int:
        return self._done

    @property
    def failed(self) -> int:
        return self._failed

    @property
    def running(self) -> int:
        return self._running

    @property
    def pending(self) -> int:
        return self._pending

    @property
    def avg_duration_s(self) -> float:
        return self._avg_duration_s

    @property
    def progress_ratio(self) -> float:
        if self._total == 0:
            return 0.0
        return (self._done + self._failed) / self._total
