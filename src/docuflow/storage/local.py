"""Local folder storage with path-traversal protection and no overwrites."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

MAX_COLLISIONS = 1000


class UnsafePathError(ValueError):
    pass


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _inside_root(self, relative: str) -> Path:
        target = (self.root / relative).resolve()
        if not target.is_relative_to(self.root):
            raise UnsafePathError("Destination is outside the output folder")
        return target

    def _claim(self, folder: str, filename: str) -> Path:
        """Atomically reserve a free file name, adding _2, _3 ... when needed."""
        directory = self._inside_root(folder)
        directory.mkdir(parents=True, exist_ok=True)
        stem, dot, ext = filename.rpartition(".")
        if not dot:
            stem, ext = filename, ""
        for i in range(1, MAX_COLLISIONS + 1):
            name = filename if i == 1 else f"{stem}_{i}{'.' + ext if ext else ''}"
            candidate = self._inside_root(str(Path(folder) / name))
            try:
                fd = os.open(candidate, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                continue
            os.close(fd)
            return candidate
        raise FileExistsError("Too many files with the same name")

    def save(self, source: Path, folder: str, filename: str, *, move: bool) -> str:
        target = self._claim(folder, filename)
        try:
            if move:
                shutil.move(str(source), target)
            else:
                shutil.copyfile(source, target)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return target.relative_to(self.root).as_posix()

    def relocate(self, current: str, folder: str, filename: str) -> str:
        source = self._inside_root(current)
        if not source.is_file():
            raise FileNotFoundError("Stored file not found")
        return self.save(source, folder, filename, move=True)

    def absolute(self, relative: str) -> Path:
        return self._inside_root(relative)

    def delete(self, relative: str) -> None:
        self._inside_root(relative).unlink(missing_ok=True)
