"""Error types (task 1.9)."""

import pytest

from melio.kernel.errors import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
    ValidationFailedError,
)


@pytest.mark.parametrize(
    ("error_type", "code"),
    [
        (DomainError, "domain_error"),
        (NotFoundError, "not_found"),
        (ForbiddenError, "forbidden"),
        (ConflictError, "conflict"),
    ],
)
def test_each_error_carries_its_code_and_details(error_type: type[DomainError], code: str) -> None:
    error = error_type("Something happened", details={"id": "123"})
    assert isinstance(error, DomainError)
    assert (error.code, error.message, error.details) == (
        code,
        "Something happened",
        {"id": "123"},
    )
    assert str(error) == "Something happened"
    assert error_type("No details").details == {}


def test_validation_failed_carries_what_is_wrong() -> None:
    error = ValidationFailedError("Brand is incomplete", details={"missing": ["name", "logo"]})
    assert error.code == "validation_failed"
    assert error.details == {"missing": ["name", "logo"]}


def test_a_more_specific_code_can_be_given() -> None:
    assert ConflictError("Email in use", code="email_taken").code == "email_taken"
