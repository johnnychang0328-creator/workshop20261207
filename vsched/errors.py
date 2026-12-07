"""Domain errors raised by business rules and mapped to API responses."""

from __future__ import annotations


class RuleError(Exception):
    """A business rule was violated. `code` is a stable machine-readable id."""

    def __init__(self, code: str, message: str, status: int = 409, detail: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.detail = detail if detail is not None else {}

    def __str__(self) -> str:
        return self.message

    def to_dict(self) -> dict:
        """Return the JSON-serialisable error body."""
        return {"error": {"code": self.code, "message": self.message, "detail": self.detail}}
