"""Money rules (task 1.6)."""

import pytest
from pydantic import ValidationError

from melio.kernel.errors import ValidationFailedError
from melio.kernel.money import Money


def eur(amount_minor: int) -> Money:
    return Money(amount_minor=amount_minor, currency="EUR")


def test_creation_and_equality() -> None:
    assert eur(1250).amount_minor == 1250
    assert eur(1250) == eur(1250)
    assert eur(1250) != Money(amount_minor=1250, currency="USD")


@pytest.mark.parametrize("amount", [12.5, 12.0, "1250", True, None])
def test_only_whole_numbers_are_accepted(amount: object) -> None:
    with pytest.raises(ValidationError):
        Money.model_validate({"amount_minor": amount, "currency": "EUR"})


@pytest.mark.parametrize("currency", ["eur", "EURO", "€", "", "EUR\n"])
def test_wrong_currency_code_is_rejected(currency: str) -> None:
    with pytest.raises(ValidationError):
        Money(amount_minor=1, currency=currency)


def test_cannot_be_changed() -> None:
    with pytest.raises(ValidationError):
        eur(1).amount_minor = 2  # type: ignore[misc]


def test_addition() -> None:
    assert eur(1250) + eur(150) == eur(1400)


def test_different_currencies_cannot_be_added() -> None:
    with pytest.raises(ValidationFailedError) as error:
        eur(100) + Money(amount_minor=100, currency="USD")
    assert error.value.code == "currency_mismatch"
    assert error.value.details == {"currencies": ["EUR", "USD"]}


def test_plain_numbers_cannot_be_added() -> None:
    with pytest.raises(TypeError):
        eur(100) + 100


def test_json_shape_and_round_trip() -> None:
    assert eur(1250).model_dump(mode="json") == {"amount_minor": 1250, "currency": "EUR"}
    assert Money.model_validate_json(eur(1250).model_dump_json()) == eur(1250)
