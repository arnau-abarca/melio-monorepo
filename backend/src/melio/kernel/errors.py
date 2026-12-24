"""Domain errors (task 1.9).

Business code raises these. The API turns them into the standard error format
(`code`, `message`, `details`) in task 1.12, so nothing here knows about HTTP.
"""

from collections.abc import Mapping
from typing import Any


class DomainError(Exception):
    """Base for every expected business error. `code` is stable and safe to show."""

    default_code = "domain_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.details: dict[str, Any] = dict(details or {})


class NotFoundError(DomainError):
    default_code = "not_found"


class ForbiddenError(DomainError):
    default_code = "forbidden"


class ConflictError(DomainError):
    default_code = "conflict"


class ValidationFailedError(DomainError):
    """The input breaks a business rule. `details` is required and says what is wrong."""

    default_code = "validation_failed"

    def __init__(self, message: str, *, details: Mapping[str, Any], code: str | None = None):
        super().__init__(message, code=code, details=details)


class NotAuthenticatedError(DomainError):
    """We do not know who is asking."""

    default_code = "not_authenticated"
