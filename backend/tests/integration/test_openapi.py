"""The committed API contract is up to date (task 1.16)."""

from melio.openapi import CONTRACT_FILE, render


def test_contract_is_up_to_date() -> None:
    assert CONTRACT_FILE.read_text(encoding="utf-8") == render(), (
        "The API changed. Run `uv run melio-openapi` and commit backend/openapi.json"
    )
