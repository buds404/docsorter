"""Background processing for uploads, so the web app answers right away and the review
queue fills in as documents finish."""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from docuflow.pipeline import Pipeline

logger = logging.getLogger(__name__)


class Worker:
    def __init__(self, pipeline: Pipeline, workers: int = 2) -> None:
        self.pipeline = pipeline
        self._executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="docuflow")
        self._in_flight: set[int] = set()
        self._lock = threading.Lock()

    def submit(self, doc_id: int) -> None:
        with self._lock:
            if doc_id in self._in_flight:
                return
            self._in_flight.add(doc_id)
        self._executor.submit(self._run, doc_id)

    def _run(self, doc_id: int) -> None:
        try:
            self.pipeline.process(doc_id)
        except Exception:  # process() handles document errors; this is a last resort
            logger.exception("Unexpected error while processing document #%s", doc_id)
        finally:
            with self._lock:
                self._in_flight.discard(doc_id)

    def resume_pending(self) -> int:
        """Pick up documents that were queued when the app last stopped."""
        ids = self.pipeline.pending_ids()
        for doc_id in ids:
            self.submit(doc_id)
        return len(ids)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
