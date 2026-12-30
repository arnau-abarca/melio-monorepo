"""The committed API contract is up to date (task 1.16) and describes every request (task 7.11)."""

import re
from typing import Any

from fastapi import FastAPI

from melio.openapi import CONTRACT_FILE, render


def operations(app: FastAPI) -> list[tuple[str, dict[str, Any]]]:
    return [
        (f"{method.upper()} {path}", operation)
        for path, methods in app.openapi()["paths"].items()
        for method, operation in methods.items()
    ]


def test_contract_is_up_to_date() -> None:
    assert CONTRACT_FILE.read_text(encoding="utf-8") == render(), (
        "The API changed. Run `uv run melio-openapi` and commit backend/openapi.json"
    )


def test_every_request_is_described(app: FastAPI) -> None:
    sections = {tag["name"] for tag in app.openapi()["tags"]}
    for name, operation in operations(app):
        assert operation["summary"], name
        assert operation.get("description"), f"{name} needs a docstring"
        assert set(operation["tags"]) <= sections, f"{name}: describe its tag in api_docs.py"
        for parameter in operation.get("parameters", []):
            if parameter["in"] == "query":
                assert parameter.get("description"), f"{name}: {parameter['name']}"


def test_every_request_has_a_short_name_of_its_own(app: FastAPI) -> None:
    names = [operation["operationId"] for _, operation in operations(app)]
    assert len(names) == len(set(names))
    assert all(re.fullmatch(r"(studio|hq)_[a-z_]+|health", name) for name in names), names


def test_every_error_says_its_code_and_has_the_same_format(app: FastAPI) -> None:
    for name, operation in operations(app):
        for status, response in operation["responses"].items():
            if status.startswith("2"):
                continue
            assert re.search(r"`[a-z_]+`", response["description"]), (name, status)
            schema = response["content"]["application/json"]["schema"]
            assert schema == {"$ref": "#/components/schemas/ErrorResponse"}, (name, status)
