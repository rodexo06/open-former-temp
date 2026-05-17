"""Async batch runner for processing BatchRow items via a shared AgentExecutor.

No Streamlit. Thread-safe via threading.Lock and threading.Event.
"""
from __future__ import annotations

import concurrent.futures
import threading
from datetime import datetime
from typing import Any, Callable, Iterator

from normer.batch.models import BatchMetrics, BatchResult, BatchRow, RowStatus
from normer.config import LLM_MODEL_NAME, explain_openai_error

_MAX_WORKERS_LIMIT = 16


def _format_batch_error(exc: Exception, max_workers: int) -> str:
    """Normaliza erros conhecidos do lote para mensagens mais acionáveis."""
    message = explain_openai_error(
        exc,
        current_model=LLM_MODEL_NAME,
        context="o processamento em lote",
    )
    lower = message.lower()
    if "429" in lower or "rate limit" in lower or "too many requests" in lower:
        return f"{message} Concorrência atual: {max_workers}."
    return message


class BatchRunner:
    """Runs BatchRow items concurrently via a ThreadPoolExecutor.

    Args:
        executor_factory: Callable ``() -> AgentExecutor`` — called ONCE on submit.
        max_workers: Thread-pool size. Must be <= 16.
    """

    def __init__(
        self,
        executor_factory: Callable[[], Any],
        max_workers: int = 4,
    ) -> None:
        if max_workers > _MAX_WORKERS_LIMIT:
            raise ValueError(
                f"max_workers must be <= {_MAX_WORKERS_LIMIT}, got {max_workers}"
            )
        self._executor_factory = executor_factory
        self._max_workers = max_workers
        self._lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._results: list[BatchResult] = []
        self._futures: list[concurrent.futures.Future] = []
        self._total_submitted: int = 0

    def submit(self, rows: list[BatchRow]) -> None:
        """Start the thread pool and queue all rows for execution.

        Calls ``executor_factory()`` exactly once; the resulting executor is
        shared across all worker threads.
        """
        self._cancel_event.clear()
        with self._lock:
            self._results = []
            self._futures = []
            self._total_submitted = len(rows)

        agent_executor = self._executor_factory()

        pool = concurrent.futures.ThreadPoolExecutor(max_workers=self._max_workers)
        futures = [
            pool.submit(self._run_row, agent_executor, row) for row in rows
        ]
        pool.shutdown(wait=False)

        with self._lock:
            self._futures = futures

    def iter_results(self) -> Iterator[BatchResult]:
        """Yield BatchResult objects as each future completes.

        Blocks until all submitted futures are done (generator-style —
        the caller iterates at its own pace).
        """
        with self._lock:
            futures = list(self._futures)

        for future in concurrent.futures.as_completed(futures):
            yield future.result()

    def get_results(self) -> list[BatchResult]:
        """Return a thread-safe snapshot of all completed BatchResult objects so far."""
        with self._lock:
            return list(self._results)

    def metrics(self) -> BatchMetrics:
        """Return a thread-safe snapshot of current BatchMetrics.

        Includes synthetic placeholder results for in-flight (RUNNING) and
        not-yet-started (PENDING) rows so the UI can poll progress while
        work is still happening.
        """
        with self._lock:
            finished = list(self._results)
            futures = list(self._futures)
            total = self._total_submitted

        running_count = sum(
            1 for f in futures if f.running() and not f.done()
        )
        pending_count = max(0, total - len(finished) - running_count)

        placeholder_row = BatchRow(index=-1, scenario="")
        synthetic: list[BatchResult] = []
        for _ in range(running_count):
            synthetic.append(
                BatchResult(
                    row=placeholder_row,
                    status=RowStatus.RUNNING,
                    output=None,
                    error=None,
                    started_at=None,
                    finished_at=None,
                    duration_s=None,
                )
            )
        for _ in range(pending_count):
            synthetic.append(
                BatchResult(
                    row=placeholder_row,
                    status=RowStatus.PENDING,
                    output=None,
                    error=None,
                    started_at=None,
                    finished_at=None,
                    duration_s=None,
                )
            )

        return BatchMetrics(finished + synthetic)

    def cancel(self) -> None:
        """Signal that pending rows should not start.

        Rows already running are NOT aborted.  Pending rows will produce a
        BatchResult with status=FAILED and error="cancelled".
        """
        self._cancel_event.set()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _run_row(self, agent_executor: Any, row: BatchRow) -> BatchResult:
        """Execute a single row; handle cancellation and exceptions."""
        if self._cancel_event.is_set():
            result = BatchResult(
                row=row,
                status=RowStatus.FAILED,
                output=None,
                error="cancelled",
                started_at=None,
                finished_at=None,
                duration_s=None,
            )
            with self._lock:
                self._results.append(result)
            return result

        from tracing import build_tracing_callbacks

        callbacks = build_tracing_callbacks()
        started_at = datetime.now()
        try:
            response = agent_executor.invoke(
                {"input": row.scenario},
                config={"callbacks": callbacks},
            )
            finished_at = datetime.now()
            result = BatchResult(
                row=row,
                status=RowStatus.DONE,
                output=str(response["output"]),
                error=None,
                started_at=started_at,
                finished_at=finished_at,
                duration_s=(finished_at - started_at).total_seconds(),
            )
        except Exception as exc: 
            finished_at = datetime.now()
            result = BatchResult(
                row=row,
                status=RowStatus.FAILED,
                output=None,
                error=_format_batch_error(exc, self._max_workers),
                started_at=started_at,
                finished_at=finished_at,
                duration_s=(finished_at - started_at).total_seconds(),
            )

        with self._lock:
            self._results.append(result)
        return result
