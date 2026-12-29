"""The HQ filters as database conditions (task 6.4)."""

from collections.abc import Iterator
from datetime import UTC, datetime, time

from sqlalchemy import ColumnElement, Text, cast, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute

from melio.modules.brands.domain.catalog import Equipment
from melio.modules.brands.domain.filters import BrandFilters, EarningsAnswer, Range
from melio.modules.brands.infrastructure.tables import BrandRecord, DishRecord


def conditions(filters: BrandFilters) -> Iterator[ColumnElement[bool]]:
    if filters.city is not None:
        yield BrandRecord.city == filters.city.standard
    if filters.cuisine is not None:
        cuisine = filters.cuisine.value
        yield or_(BrandRecord.main_cuisine == cuisine, BrandRecord.secondary_cuisine == cuisine)
    if filters.food_format is not None:
        yield BrandRecord.food_format == filters.food_format.value
    if filters.equipment:
        yield or_(*(_has(equipment) for equipment in filters.equipment))
    if filters.average_price != Range():
        yield _average_price(filters.average_price)
    if filters.earnings != Range():
        yield or_(
            _within(BrandRecord.desired_earnings_minor, filters.earnings),
            BrandRecord.id.in_(
                select(DishRecord.brand_id).where(
                    _within(DishRecord.own_earnings_minor, filters.earnings)
                )
            ),
        )
    if filters.earnings_answer is not None:
        yield _answered(filters.earnings_answer)
    if filters.complexity is not None:
        yield BrandRecord.complexity == filters.complexity.value
    if filters.status is not None:
        yield BrandRecord.status == filters.status.value
    if (first := filters.created.lowest) is not None:
        yield BrandRecord.created_at >= datetime.combine(first, time.min, UTC)
    if (last := filters.created.highest) is not None:
        yield BrandRecord.created_at <= datetime.combine(last, time.max, UTC)


def _has(equipment: Equipment) -> ColumnElement[bool]:
    """Looks in the text of the saved list, which works in SQLite and in PostgreSQL. Quotes in a
    description are saved as \\", so what a creator writes cannot look like a value."""
    return cast(BrandRecord.equipment, Text).contains(f'"value": "{equipment.value}"')


def _within(column: InstrumentedAttribute[int | None], wanted: Range[int]) -> ColumnElement[bool]:
    found: ColumnElement[bool] = column.is_not(None)
    if wanted.lowest is not None:
        found &= column >= wanted.lowest
    if wanted.highest is not None:
        found &= column <= wanted.highest
    return found


def _average_price(wanted: Range[int]) -> ColumnElement[bool]:
    """The same average as `average_price` in the domain, to the nearest cent, without dividing:
    databases do not round alike."""
    price = DishRecord.price_minor
    # The average is the whole part of (2 * sum + count) / (2 * count).
    above, below = 2 * func.sum(price) + func.count(price), 2 * func.count(price)
    query = select(DishRecord.brand_id).where(price.is_not(None)).group_by(DishRecord.brand_id)
    if wanted.lowest is not None:
        query = query.having(above >= below * wanted.lowest)
    if wanted.highest is not None:
        query = query.having(above < below * (wanted.highest + 1))
    return BrandRecord.id.in_(query)


def _answered(answer: EarningsAnswer) -> ColumnElement[bool]:
    a_dish_has_its_own = BrandRecord.id.in_(
        select(DishRecord.brand_id).where(DishRecord.own_earnings_minor.is_not(None))
    )
    match answer:
        case EarningsAnswer.AMOUNT:
            return or_(BrandRecord.desired_earnings_minor.is_not(None), a_dish_has_its_own)
        case EarningsAnswer.NOT_SURE:
            return BrandRecord.desired_earnings_not_sure.is_(True)
        case EarningsAnswer.NOT_ASKED:
            return BrandRecord.desired_earnings_not_sure.is_(None) & ~a_dish_has_its_own
