"""How a brand looks in a response (tasks 2.13 and 3.11)."""

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field

from melio.infra.schemas import CityOut
from melio.kernel.events import ActorType
from melio.kernel.money import Money
from melio.modules.brands.application.view import BrandView
from melio.modules.brands.domain.brand import Brand, BrandStatus
from melio.modules.brands.domain.catalog import Choice, Cuisine, Equipment, FoodFormat
from melio.modules.brands.domain.checklist import Item, MissingItem
from melio.modules.brands.domain.details import ComplexityLevel, Detail, known_details
from melio.modules.brands.domain.menu import DesiredEarnings, Dish
from melio.modules.brands.domain.recipe import Recipe
from melio.modules.brands.domain.version import BrandVersion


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


def _format(choice: Choice[FoodFormat] | None) -> FoodFormatOut | None:
    return FoodFormatOut.model_validate(_fields(choice)) if choice else None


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
        return cls(
            id=brand.id,
            status=brand.status,
            main_cuisine=_cuisine(brand.main_cuisine),
            secondary_cuisine=_cuisine(brand.secondary_cuisine),
            food_format=_format(brand.food_format),
            summary=brand.summary,
            city=CityOut.from_domain(brand.city) if brand.city else None,
            missing_from_concept=list(brand.missing_from_concept),
            created_at=brand.created_at,
        )


_ESTIMATED = "The fields that the assistant estimated or proposed. The creator gave the rest."


def _value[T](detail: Detail[T] | None) -> T | None:
    return detail.value if detail else None


def _estimates(*records: Any) -> list[str]:
    return [name for name, detail in known_details(*records).items() if detail.is_estimate]


class ColorOut(BaseModel):
    hex: str = Field(examples=["#E4572E"])
    name: str | None


class IdentityOut(BaseModel):
    name: str | None
    story: str | None
    tone_of_voice: str | None
    colors: list[ColorOut] | None
    typography: str | None
    logo_idea: str | None = Field(description="In words. The logos are made from it later.")
    packaging_idea: str | None = Field(
        description="In words, and simple enough for any partner restaurant"
    )


class StrategyOut(BaseModel):
    target_customer: str | None
    positioning: str | None
    value_proposition: str | None


class EquipmentOut(BaseModel):
    value: Equipment
    description: str | None = Field(description="Only with `other`: what it is")


class ComplexityOut(BaseModel):
    level: ComplexityLevel = Field(description="How hard the menu is for a kitchen")
    reason: str


class ProductionOut(BaseModel):
    equipment: list[EquipmentOut] | None
    techniques: list[str] | None
    complexity: ComplexityOut | None


class DesiredEarningsOut(BaseModel):
    """What the creator would like to earn per dish sold. Never agreed or guaranteed."""

    answer: Literal["not_asked", "not_sure", "amount"]
    amount: Money | None = Field(description="Only with `amount`. It can be zero.")

    @classmethod
    def from_domain(cls, earnings: DesiredEarnings | None) -> Self:
        if earnings is None:
            return cls(answer="not_asked", amount=None)
        return cls(answer="not_sure" if earnings.not_sure else "amount", amount=earnings.amount)


class DishOut(BaseModel):
    id: UUID
    name: str
    description: str | None
    main_ingredients: list[str] | None
    price: Money | None
    price_is_indicative: bool = Field(
        description="True until real kitchen costs are known. Always show it with the price."
    )
    price_includes_vat: bool
    desired_earnings: Money | None = Field(
        description="What applies to this dish: its own amount or the one for the menu"
    )
    has_own_earnings: bool = Field(
        description="It keeps its own amount when the one for the menu changes"
    )
    earnings_percentage: float | None = Field(
        description="Desired earnings as a percentage of the price, such as 12.5"
    )
    estimated_fields: list[str] = Field(description=_ESTIMATED)

    @classmethod
    def from_domain(cls, brand: Brand, dish: Dish) -> Self:
        ingredients = _value(dish.main_ingredients)
        percentage = brand.earnings_percentage(dish)
        return cls(
            id=dish.id,
            name=dish.name.value,
            description=_value(dish.description),
            main_ingredients=list(ingredients) if ingredients else None,
            price=_value(dish.price),
            price_is_indicative=dish.price_is_indicative,
            price_includes_vat=dish.price_includes_vat,
            desired_earnings=brand.earnings_for(dish),
            has_own_earnings=dish.own_earnings is not None,
            earnings_percentage=float(percentage) if percentage is not None else None,
            estimated_fields=_estimates(dish),
        )


class RecipeOut(BaseModel):
    """It belongs to the creator."""

    id: UUID
    name: str
    original_text: str = Field(description="Exactly as the creator gave it. It never changes.")
    is_transcription: bool = Field(
        description="The assistant copied it from an image: the file has the exact original"
    )
    adapted_text: str | None = Field(description="The assistant's version, if there is one")
    source_message_id: UUID | None = Field(description="If it came in a message")
    source_file_id: UUID | None = Field(description="If it came in a file")
    dish_id: UUID | None = Field(description="The dish that is made with it, if any")

    @classmethod
    def from_domain(cls, recipe: Recipe) -> Self:
        return cls(
            id=recipe.id,
            name=recipe.name,
            original_text=recipe.original_text,
            is_transcription=recipe.is_transcription,
            adapted_text=recipe.adapted_text,
            source_message_id=recipe.source.message_id,
            source_file_id=recipe.source.file_id,
            dish_id=recipe.dish_id,
        )


class BrandContentOut(BaseModel):
    """Everything in a brand, now or in an earlier version."""

    status: BrandStatus
    main_cuisine: CuisineOut | None
    secondary_cuisine: CuisineOut | None = Field(description="Only for a fusion")
    food_format: FoodFormatOut | None
    summary: str | None
    city: CityOut | None
    identity: IdentityOut
    logo_file_id: UUID | None = Field(
        description="The chosen logo: its creator downloads it with `/files/{id}`"
    )
    strategy: StrategyOut
    production: ProductionOut
    estimated_fields: list[str] = Field(
        description=f"Of identity, strategy and production. {_ESTIMATED}"
    )
    dishes: list[DishOut] = Field(description="In the order of the menu")
    recipes: list[RecipeOut] = Field(description="Oldest first")
    average_dish_price: Money | None = Field(description="Of the dishes that have a price")
    desired_earnings: DesiredEarningsOut = Field(description="The answer for the whole menu")

    @classmethod
    def from_brand(cls, brand: Brand, **more: Any) -> Self:
        identity, strategy, production = brand.identity, brand.strategy, brand.production
        colors, equipment = _value(identity.colors), _value(production.equipment)
        techniques, complexity = _value(production.techniques), _value(production.complexity)
        return cls(
            status=brand.status,
            main_cuisine=_cuisine(brand.main_cuisine),
            secondary_cuisine=_cuisine(brand.secondary_cuisine),
            food_format=_format(brand.food_format),
            summary=brand.summary,
            city=CityOut.from_domain(brand.city) if brand.city else None,
            identity=IdentityOut(
                name=_value(identity.name),
                story=_value(identity.story),
                tone_of_voice=_value(identity.tone_of_voice),
                colors=[ColorOut(hex=c.hex, name=c.name) for c in colors] if colors else None,
                typography=_value(identity.typography),
                logo_idea=_value(identity.logo_idea),
                packaging_idea=_value(identity.packaging_idea),
            ),
            logo_file_id=brand.logo_file_id,
            strategy=StrategyOut(
                target_customer=_value(strategy.target_customer),
                positioning=_value(strategy.positioning),
                value_proposition=_value(strategy.value_proposition),
            ),
            production=ProductionOut(
                equipment=[
                    EquipmentOut(value=e.value, description=e.description) for e in equipment
                ]
                if equipment
                else None,
                techniques=list(techniques) if techniques else None,
                complexity=ComplexityOut(level=complexity.level, reason=complexity.reason)
                if complexity
                else None,
            ),
            estimated_fields=_estimates(identity, strategy, production),
            dishes=[DishOut.from_domain(brand, dish) for dish in brand.dishes],
            recipes=[RecipeOut.from_domain(recipe) for recipe in brand.recipes],
            average_dish_price=brand.average_dish_price,
            desired_earnings=DesiredEarningsOut.from_domain(brand.desired_earnings),
            **more,
        )


class MissingItemOut(BaseModel):
    code: Item = Field(description="Never changes, so use it to decide what to show")
    label: str = Field(description="In English, with the part that is missing")

    @classmethod
    def from_domain(cls, item: MissingItem) -> Self:
        return cls(code=item.code, label=item.label)


class MissingOut(BaseModel):
    to_accept: list[MissingItemOut] = Field(
        description="What the written concept needs before the creator can accept it"
    )
    to_confirm: list[MissingItemOut] = Field(
        description="Everything needed to confirm the brand, including what is in `to_accept`"
    )


class BrandDetailOut(BrandContentOut):
    id: UUID
    created_at: datetime
    version: int = Field(description="The number of the current version. 0 if it is still new.")
    concept_accepted_at: datetime | None = Field(
        description="When the creator accepted the written concept. Later changes do not undo it."
    )
    missing: MissingOut

    @classmethod
    def from_view(cls, view: BrandView) -> Self:
        return cls.from_brand(
            view.brand,
            id=view.brand.id,
            created_at=view.brand.created_at,
            version=view.version,
            concept_accepted_at=view.brand.concept_accepted_at,
            missing=MissingOut(
                to_accept=[MissingItemOut.from_domain(item) for item in view.to_accept],
                to_confirm=[MissingItemOut.from_domain(item) for item in view.to_confirm],
            ),
        )


class BrandVersionOut(BaseModel):
    number: int = Field(description="The first one is 1")
    changed_by: ActorType = Field(description="`agent` is the assistant")
    created_at: datetime
    brand: BrandContentOut = Field(description="The whole brand, as it was in this version")

    @classmethod
    def from_domain(cls, version: BrandVersion) -> Self:
        return cls(
            number=version.number,
            changed_by=version.actor_type,
            created_at=version.created_at,
            brand=BrandContentOut.from_brand(version.brand),
        )


class BrandVersionListOut(BaseModel):
    items: list[BrandVersionOut] = Field(description="Newest first")
