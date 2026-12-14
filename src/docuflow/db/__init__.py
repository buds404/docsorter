"""Database layer (SQLAlchemy 2.0). SQLite by default; PostgreSQL by changing DATABASE_URL."""

from docuflow.db.models import (
    Base,
    Document,
    DocumentField,
    DocumentPage,
    DocumentStatus,
    FolderSetting,
    ProcessingEvent,
)
from docuflow.db.session import Database

__all__ = [
    "Base",
    "Database",
    "Document",
    "DocumentField",
    "DocumentPage",
    "DocumentStatus",
    "FolderSetting",
    "ProcessingEvent",
]
