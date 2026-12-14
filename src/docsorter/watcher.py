"""Watch the inbox folder and process new files automatically (simple, dependency-free
polling). A file is processed once its size has stopped changing, so half-copied files
are not picked up."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from docsorter.extract import UnsupportedFileError
from docsorter.pipeline import FileTooLargeError, Pipeline

logger = logging.getLogger(__name__)


class InboxWatcher:
    def __init__(self, pipeline: Pipeline, inbox: Path, interval_s: float = 3.0) -> None:
        self.pipeline = pipeline
        self.inbox = inbox
        self.interval_s = interval_s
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
                result = self.pipeline.process(path)
                processed += 0 if result.duplicate else 1
            except (UnsupportedFileError, FileTooLargeError) as exc:
                logger.warning("Rejected %s: %s", path.name, exc)
            except Exception:
                logger.exception("Failed to process %s", path.name)
            if path.exists():
                self._done[path] = signature
        return processed

    def run_forever(self) -> None:
        logger.info("Watching %s (Ctrl+C to stop)", self.inbox)
        while True:
            self.scan_once()
            time.sleep(self.interval_s)
