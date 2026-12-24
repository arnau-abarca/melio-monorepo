"""How a brand looks in a response (task 2.13)."""

from datetime import datetime
from enum import StrEnum
from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field

from melio.infra.schemas import CityOut
from melio.modules.brands.domain.brand import Brand, BrandStatus
from melio.modules.brands.domain.catalog import Choice, Cuisine, FoodFormat


class CuisineOut(BaseModel):
    value: Cuisine
    description: str | None = Field(description="Only with `other`: what it is")


class FoodFormatOut(BaseModel):
    value: FoodFormat
    description: str | None = Field(description="Only with `other`: what it is")


def _fields[T: StrEnum](choice: Choice[T]) -> dict[str, T | str | None]:
    return {"value": choice.value, "description": choice.description}


def _cuisine(choice: Choice[Cuisine] | None) -> CuisineOut | None:
    return CuisineOut.model_validate(_fields(choice)) if choice else None


class BrandOut(BaseModel):
    id: UUID
    status: BrandStatus
    main_cuisine: CuisineOut | None
    secondary_cuisine: CuisineOut | None = Field(description="Only for a fusion")
    food_format: FoodFormatOut | None
    summary: str | None
    city: CityOut | None
    missing_from_concept: list[str] = Field(
        description="What the restaurant concept still needs, most important first"
    )
    created_at: datetime

    @classmethod
    def from_domain(cls, brand: Brand) -> Self:
        food_format = brand.food_format
        return cls(
            id=brand.id,
            status=brand.status,
            main_cuisine=_cuisine(brand.main_cuisine),
            secondary_cuisine=_cuisine(brand.secondary_cuisine),
            food_format=FoodFormatOut.model_validate(_fields(food_format)) if food_format else None,
            summary=brand.summary,
            city=CityOut.from_domain(brand.city) if brand.city else None,
            missing_from_concept=list(brand.missing_from_concept),
            created_at=brand.created_at,
        )
