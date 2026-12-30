"""Money (task 1.6): whole-number minor units plus a currency, never decimals.

12.50 euros is `Money(amount_minor=1250, currency="EUR")`. Negative amounts are
allowed here; a rule such as "a price is above zero" belongs to the module that owns it.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints

from melio.kernel.errors import ValidationFailedError

# Checks the ISO 4217 shape (three capital letters), not the full list of currencies.
CurrencyCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]


class Money(BaseModel):
    """JSON shape: `{"amount_minor": 1250, "currency": "EUR"}`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    amount_minor: StrictInt = Field(description="In cents: 1250 is €12.50", examples=[1250])
    currency: CurrencyCode = Field(examples=["EUR"])

    def __add__(self, other: object) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        if self.currency != other.currency:
            raise ValidationFailedError(
                "Amounts in different currencies cannot be added",
                code="currency_mismatch",
                details={"currencies": [self.currency, other.currency]},
            )
        return Money(amount_minor=self.amount_minor + other.amount_minor, currency=self.currency)
