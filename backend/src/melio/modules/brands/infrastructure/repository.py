"""Saves and loads brands (task 2.3)."""

from enum import StrEnum
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from melio.kernel.cities import City
from melio.kernel.errors import NotFoundError
from melio.modules.brands.domain.brand import Brand, BrandStatus
from melio.modules.brands.domain.catalog import Choice, Cuisine, FoodFormat
from melio.modules.brands.infrastructure.tables import BrandRecord


class BrandRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, brand: Brand) -> None:
        record = BrandRecord(id=brand.id, creator_id=brand.creator_id, created_at=brand.created_at)
        _fill(record, brand)
        self._session.add(record)
        await self._session.flush()

    async def save(self, brand: Brand) -> None:
        _fill(await self._record(brand.id, brand.creator_id), brand)
        await self._session.flush()

    async def get(self, brand_id: UUID, *, creator_id: UUID) -> Brand:
        """Another creator's brand is "not found", so nobody learns that it exists."""
        return _to_brand(await self._record(brand_id, creator_id))

    async def get_for_hq(self, brand_id: UUID) -> Brand:
        """Whoever it belongs to. Never use it in a creator's request."""
        record = await self._session.get(BrandRecord, brand_id)
        if record is None:
            raise _not_found()
        return _to_brand(record)

    async def list_newest_first(self, *, limit: int, before: UUID | None = None) -> list[Brand]:
        """Every creator's. IDs sort by creation time, so `before` continues after the last one."""
        query = select(BrandRecord).order_by(BrandRecord.id.desc()).limit(limit)
        if before is not None:
            query = query.where(BrandRecord.id < before)
        return [_to_brand(record) for record in await self._session.scalars(query)]

    async def list_for_creator(self, creator_id: UUID) -> list[Brand]:
        query = (
            select(BrandRecord)
            .where(BrandRecord.creator_id == creator_id)
            .order_by(BrandRecord.id.desc())
        )
        return [_to_brand(record) for record in await self._session.scalars(query)]

    async def _record(self, brand_id: UUID, creator_id: UUID) -> BrandRecord:
        record = await self._session.get(BrandRecord, brand_id)
        if record is None or record.creator_id != creator_id:
            raise _not_found()
        return record


def _not_found() -> NotFoundError:
    return NotFoundError("This brand does not exist", code="brand_not_found")


def _fill(record: BrandRecord, brand: Brand) -> None:
    main, secondary, food_format = brand.main_cuisine, brand.secondary_cuisine, brand.food_format
    record.status = brand.status.value
    record.main_cuisine = main.value.value if main else None
    record.main_cuisine_description = main.description if main else None
    record.secondary_cuisine = secondary.value.value if secondary else None
    record.secondary_cuisine_description = secondary.description if secondary else None
    record.food_format = food_format.value.value if food_format else None
    record.food_format_description = food_format.description if food_format else None
    record.summary = brand.summary
    record.original_words = list(brand.original_words)
    record.city_as_written = brand.city.as_written if brand.city else None
    record.city = brand.city.standard if brand.city else None
    record.city_from_profile = brand.city_from_profile
    record.market = brand.market.value if brand.market else None


def _choice[T: StrEnum](
    options: type[T], value: str | None, description: str | None
) -> Choice[T] | None:
    return Choice(options(value), description) if value is not None else None


def _to_brand(record: BrandRecord) -> Brand:
    city = None
    if record.city_as_written is not None and record.city is not None:
        city = City(as_written=record.city_as_written, standard=record.city)
    return Brand(
        id=record.id,
        creator_id=record.creator_id,
        status=BrandStatus(record.status),
        main_cuisine=_choice(Cuisine, record.main_cuisine, record.main_cuisine_description),
        secondary_cuisine=_choice(
            Cuisine, record.secondary_cuisine, record.secondary_cuisine_description
        ),
        food_format=_choice(FoodFormat, record.food_format, record.food_format_description),
        summary=record.summary,
        original_words=tuple(record.original_words),
        city=city,
        city_from_profile=record.city_from_profile,
        created_at=record.created_at,
    )
