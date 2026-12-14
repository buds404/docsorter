"""Storage interface. LocalStorage is built in. A Google Drive adapter can implement the
same interface later without touching the rest of the pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class Storage(Protocol):
    def save(self, source: Path, folder: str, filename: str, *, move: bool) -> str:
        """Store `source` under `folder/filename`. Never overwrites an existing file.
        Returns the final relative path."""
        ...

    def relocate(self, current: str, folder: str, filename: str) -> str:
        """Move an already stored file to a new folder. Returns the new relative path."""
        ...
