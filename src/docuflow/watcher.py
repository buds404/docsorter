"""Watch the inbox folder and queue new files automatically (simple, dependency-free
polling). A file is picked up once its size has stopped changing, so half-copied files
are not read."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from docuflow.errors import DocuFlowError, DuplicateFileError
from docuflow.pipeline import Pipeline

logger = logging.getLogger(__name__)


class InboxWatcher:
    def __init__(
        self,
        pipeline: Pipeline,
        inbox: Path,
        interval_s: float = 3.0,
        heartbeat: Path | None = None,
    ) -> None:
        self.pipeline = pipeline
        self.inbox = inbox
        self.interval_s = interval_s
        self.heartbeat = heartbeat
        self._pending: dict[Path, int] = {}
        self._done: dict[Path, tuple[int, float]] = {}

    def scan_once(self) -> int:
        processed = 0
        for path in sorted(self.inbox.iterdir()):
            if not path.is_file() or path.is_symlink() or path.name.startswith("."):
                continue
            stat = path.stat()
            signature = (stat.st_size, stat.st_mtime)
            if self._done.get(path) == signature:
                continue
            if self._pending.get(path) != stat.st_size:
                self._pending[path] = stat.st_size  # wait one more cycle
                continue
            self._pending.pop(path, None)
            try:
                result = self.pipeline.ingest(
                    path, source="watcher", move=not self.pipeline.settings.keep_originals
                )
                self.pipeline.process(result.document_id)
                processed += 1
            except DuplicateFileError:
                logger.info("Skipped %s: already uploaded", path.name)
            except DocuFlowError as exc:
                logger.warning("Rejected %s: %s", path.name, exc)
            except Exception:
                logger.exception("Failed to process %s", path.name)
            if path.exists():
                self._done[path] = signature
        self._beat()
        return processed

    def _beat(self) -> None:
        """Touch the heartbeat file, so a health check can tell the watcher is alive."""
        if self.heartbeat is not None:
            try:
                self.heartbeat.touch()
            except OSError:
                logger.debug("Could not update the heartbeat file")

    def run_forever(self) -> None:
        logger.info("Watching %s (Ctrl+C to stop)", self.inbox)
        while True:
            self.scan_once()
            time.sleep(self.interval_s)
