"""SQLite log of every processed document. All queries are parameterized."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256        TEXT NOT NULL UNIQUE,
    original_name TEXT NOT NULL,
    stored_path   TEXT,
    file_kind     TEXT,
    doc_type      TEXT,
    confidence    REAL,
    provider      TEXT,
    fields_json   TEXT,
    status        TEXT NOT NULL,
    used_ocr      INTEGER NOT NULL DEFAULT 0,
    error         TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
CREATE INDEX IF NOT EXISTS idx_documents_type ON documents(doc_type);
"""

STATUS_ORGANIZED = "organized"
STATUS_REVIEW = "needs_review"
STATUS_FAILED = "failed"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._tx() as cur:
            cur.executescript(SCHEMA)

    @contextmanager
    def _tx(self):  # type: ignore[no-untyped-def]
        with self._lock:
            cur = self._conn.cursor()
            try:
                yield cur
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
            finally:
                cur.close()

    def find_by_hash(self, sha256: str) -> dict[str, Any] | None:
        with self._tx() as cur:
            row = cur.execute("SELECT * FROM documents WHERE sha256 = ?", (sha256,)).fetchone()
        return _row(row)

    def get(self, doc_id: int) -> dict[str, Any] | None:
        with self._tx() as cur:
            row = cur.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return _row(row)

    def insert(self, **values: Any) -> int:
        values = {**values, "created_at": _now(), "updated_at": _now()}
        if "fields" in values:
            values["fields_json"] = json.dumps(values.pop("fields"))
        columns = ", ".join(values)
        placeholders = ", ".join("?" for _ in values)
        with self._tx() as cur:
            cur.execute(
                f"INSERT INTO documents ({columns}) VALUES ({placeholders})",  # noqa: S608 (keys are ours)
                tuple(values.values()),
            )
            return int(cur.lastrowid or 0)

    def update(self, doc_id: int, **values: Any) -> None:
        allowed = {"stored_path", "doc_type", "confidence", "provider", "fields", "status", "error"}
        if not set(values) <= allowed:
            raise ValueError("Unexpected column")
        if "fields" in values:
            values["fields_json"] = json.dumps(values.pop("fields"))
        values["updated_at"] = _now()
        assignments = ", ".join(f"{k} = ?" for k in values)
        with self._tx() as cur:
            cur.execute(
                f"UPDATE documents SET {assignments} WHERE id = ?",  # noqa: S608 (keys are allow-listed)
                (*values.values(), doc_id),
            )

    def list(self, status: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        query = "SELECT * FROM documents"
        params: tuple[Any, ...] = ()
        if status:
            query += " WHERE status = ?"
            params = (status,)
        query += " ORDER BY id DESC LIMIT ?"
        with self._tx() as cur:
            rows = cur.execute(query, (*params, limit)).fetchall()
        return [r for r in (_row(x) for x in rows) if r]

    def stats(self) -> dict[str, Any]:
        with self._tx() as cur:
            total = cur.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            by_status = dict(
                cur.execute("SELECT status, COUNT(*) FROM documents GROUP BY status").fetchall()
            )
            by_type = dict(
                cur.execute(
                    "SELECT doc_type, COUNT(*) FROM documents WHERE doc_type IS NOT NULL "
                    "GROUP BY doc_type"
                ).fetchall()
            )
            avg = cur.execute(
                "SELECT AVG(confidence) FROM documents WHERE confidence IS NOT NULL"
            ).fetchone()[0]
        return {
            "total": total,
            "by_status": by_status,
            "by_type": by_type,
            "avg_confidence": round(avg, 2) if avg is not None else None,
        }

    def close(self) -> None:
        self._conn.close()


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    data["fields"] = json.loads(data.pop("fields_json") or "{}")
    data["used_ocr"] = bool(data["used_ocr"])
    return data
