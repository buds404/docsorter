"""Errors with messages that are safe to show to users. They never include document
contents, file system paths or internal details."""

from __future__ import annotations


class DocuFlowError(Exception):
    """Base class. `str(error)` is a plain-language message for the user."""

    status_code = 400


class FileTooLargeError(DocuFlowError):
    status_code = 413


class DuplicateFileError(DocuFlowError):
    status_code = 409

    def __init__(self, message: str, existing_id: int) -> None:
        super().__init__(message)
        self.existing_id = existing_id


class DocumentNotFoundError(DocuFlowError):
    status_code = 404


class InvalidStateError(DocuFlowError):
    status_code = 409


class FieldValidationError(DocuFlowError):
    status_code = 422

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("Some values need fixing")
        self.errors = errors
