"""The standard error format (task 1.12): always `code`, `message` and `details`."""

from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException

from melio.kernel.errors import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotAuthenticatedError,
    NotFoundError,
    ValidationFailedError,
)


class ErrorResponse(BaseModel):
    code: str = Field(
        description="Never changes, so use it to decide what to do", examples=["email_taken"]
    )
    message: str = Field(description="In English, for developers")
    details: dict[str, Any] = Field(description="Depends on the code. It can be empty.")


_STATUS: dict[type[DomainError], int] = {
    NotAuthenticatedError: 401,
    ForbiddenError: 403,
    NotFoundError: 404,
    ConflictError: 409,
    ValidationFailedError: 422,
}


def _response(
    status: int, code: str, message: str, details: dict[str, Any] | None = None
) -> JSONResponse:
    body = ErrorResponse(code=code, message=message, details=details or {})
    return JSONResponse(body.model_dump(mode="json"), status_code=status)


async def _domain_error(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, DomainError)  # noqa: S101
    status = next((_STATUS[t] for t in type(error).__mro__ if t in _STATUS), 400)
    return _response(status, error.code, error.message, error.details)


async def _invalid_request(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, RequestValidationError)  # noqa: S101
    # Only where and why: the value sent may contain personal data.
    problems = [
        {"field": ".".join(str(part) for part in e["loc"]), "problem": e["msg"]}
        for e in error.errors()
    ]
    return _response(422, "invalid_request", "The request is not valid", {"errors": problems})


async def _http_error(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, HTTPException)  # noqa: S101
    status = HTTPStatus(error.status_code)
    response = _response(status, status.name.lower(), str(error.detail))
    response.headers.update(error.headers or {})
    return response


async def _unexpected_error(_: Request, __: Exception) -> JSONResponse:
    # The server log has the full error. The caller never sees it.
    return _response(500, "internal_error", "Something went wrong on our side")


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain_error)
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
