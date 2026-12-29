"""The brand actions offered to the AI agent (tasks 2.11 and 3.8 to 3.10).

They use the same use cases as people do. The creator's own words come from our code, so
the model can never reword them (FR-11).
"""

from collections.abc import Mapping
from decimal import Decimal
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import Field, WithJsonSchema, model_validator

from melio.infra.agent_actions import ActionInput, ActionScope, AgentAction, ApprovalLevel
from melio.infra.context import Context
from melio.kernel.events import ActorType
from melio.kernel.languages import Language
from melio.kernel.money import Money
from melio.modules import partners
from melio.modules.brands.application.concept import ConceptInput, save_restaurant_concept
from melio.modules.brands.application.draft import (
    BrandDraft,
    save_brand_draft,
    set_desired_earnings,
)
from melio.modules.brands.application.for_ai import (
    concept_for_ai,
    earnings_for_ai,
    missing_for_ai,
    recipes_for_ai,
)
from melio.modules.brands.application.logo import logo_with_number
from melio.modules.brands.application.recipes import (
    RecipePart,
    original_from_file,
    original_from_messages,
    save_recipe,
)
from melio.modules.brands.domain.brand import Brand
from melio.modules.brands.domain.catalog import Choice, Cuisine, Equipment, FoodFormat
from melio.modules.brands.domain.details import (
    Color,
    Complexity,
    ComplexityLevel,
    Detail,
    Identity,
    Production,
    Strategy,
)
from melio.modules.brands.domain.menu import CURRENCY, DesiredEarnings, Dish, DishUpdate
from melio.modules.brands.infrastructure.repository import BrandRepository

_OTHER = "Only with `other`: what it is, in a few words, such as Peruvian."


class SaveRestaurantConceptInput(ActionInput):
    # About the conversation, not the brand, so `ai` is the one that saves it (C6).
    language: Language = Field(
        description="The language you are replying in: Spanish, Catalan or English."
    )
    main_cuisine: Cuisine | None = Field(
        None, description="The most specific match. Leave it out if the creator has not said it."
    )
    main_cuisine_description: str | None = Field(None, description=_OTHER)
    secondary_cuisine: Cuisine | None = Field(
        None,
        description="Only for a fusion. If you send `main_cuisine` without it, the concept "
        "stops being a fusion.",
    )
    secondary_cuisine_description: str | None = Field(None, description=_OTHER)
    food_format: FoodFormat | None = Field(None, description="The most specific match.")
    food_format_description: str | None = Field(
        None, description="Only with `other`: what it is, in a few words, such as ceviche."
    )
    summary: str | None = Field(
        None,
        description="The concept in one sentence of up to 300 characters, in the creator's "
        "language.",
    )
    city: str | None = Field(
        None,
        description="The specific city or town for the restaurant, exactly as the creator "
        "wrote it. Never a larger city nearby.",
    )


async def _save_restaurant_concept(
    ctx: Context, scope: ActionScope, given: SaveRestaurantConceptInput
) -> Mapping[str, Any]:
    concept = ConceptInput(
        original_words=scope.creator_words, **given.model_dump(mode="json", exclude={"language"})
    )
    brand = await save_restaurant_concept(
        ctx, scope.brand_id, concept, creator_id=scope.creator_id, actor=ActorType.AGENT
    )
    return await _saved(ctx, brand, concept=concept_for_ai(brand))


# Euros, because that is how people and the model write prices. Exact: never a float.
Euros = Annotated[Decimal, Field(decimal_places=2), WithJsonSchema({"type": "number"})]


def _money(euros: Decimal) -> Money:
    return Money(amount_minor=int(euros * 100), currency=CURRENCY)


class _MarkedInput(ActionInput):
    """Values that may come from the creator or from the agent. Unmarked ones are estimates."""

    stated: list[str] = Field(
        default_factory=list,
        description="The names of the fields in this same object that the creator gave or "
        "clearly approved. Anything you worked out or proposed stays out, and is saved as "
        "your estimate.",
    )

    @model_validator(mode="after")
    def _only_what_is_sent(self) -> Self:
        sent = {name for name, value in self if value is not None} - {"stated"}
        if unknown := sorted(set(self.stated) - sent):
            raise ValueError(f"stated names fields that are not sent here: {', '.join(unknown)}")
        return self

    def detail[T](self, field: str, value: T | None) -> Detail[T] | None:
        return Detail(value, is_estimate=field not in self.stated) if value is not None else None


class ColorInput(ActionInput):
    hex: str = Field(description="Such as #FF6600.")
    name: str | None = Field(None, description="Such as burnt orange.")


class EquipmentInput(ActionInput):
    value: Equipment
    description: str | None = Field(
        None, description="Only with `other`: what it is, in a few words, such as smoker."
    )


class ComplexityInput(ActionInput):
    level: ComplexityLevel
    reason: str = Field(description="Why, in one or two sentences.")


class _DishInput(_MarkedInput):
    description: str | None = Field(None, description="One or two sentences.")
    main_ingredients: list[str] | None = Field(None, description="The complete list.")
    price: Euros | None = Field(None, description="In euros, VAT included, such as 12.5.")

    def details(self) -> dict[str, Any]:
        ingredients = tuple(self.main_ingredients) if self.main_ingredients is not None else None
        price = _money(self.price) if self.price is not None else None
        return {
            "description": self.detail("description", self.description),
            "main_ingredients": self.detail("main_ingredients", ingredients),
            "price": self.detail("price", price),
        }


class NewDishInput(_DishInput):
    name: str


class ChangedDishInput(_DishInput):
    dish: str = Field(description="The name it has now.")
    new_name: str | None = Field(None, description="Only to rename it.")


class LogoInput(ActionInput):
    source: Literal["file", "generated"] = Field(
        description="`file` is an image that the creator attached, and `generated` is a logo "
        "made by Melio."
    )
    number: int = Field(description="The number of the file, or of the logo made by Melio.")


class SaveBrandDraftInput(_MarkedInput):
    name: str | None = Field(None, description="The name of the restaurant.")
    story: str | None = Field(None, description="Up to 2000 characters.")
    tone_of_voice: str | None = None
    colors: list[ColorInput] | None = Field(
        None, description="1 to 6 colors. Replaces the saved list."
    )
    typography: str | None = None
    logo_idea: str | None = Field(
        None, description="What the logo could look like, in one to three sentences."
    )
    logo: LogoInput | None = Field(
        None,
        description="The logo of the brand. Only when the creator clearly says which image they "
        "want as their logo. Never choose it for them.",
    )
    packaging_idea: str | None = Field(
        None,
        description="How the food could be packed, in one to three sentences: stickers, sleeves "
        "or stamps on standard containers.",
    )
    target_customer: str | None = None
    positioning: str | None = None
    value_proposition: str | None = None
    equipment: list[EquipmentInput] | None = Field(
        None,
        description="What a kitchen needs to cook the whole menu. Work it out yourself, and "
        "never ask. Replaces the saved list.",
    )
    techniques: list[str] | None = Field(
        None, description="Cooking techniques for the whole menu. Replaces the saved list."
    )
    complexity: ComplexityInput | None = Field(
        None, description="How hard the whole menu is to produce."
    )
    remove_dishes: list[str] = Field(
        default_factory=list, description="Names of dishes to take off the menu."
    )
    change_dishes: list[ChangedDishInput] = Field(
        default_factory=list, description="Dishes already on the menu, with only what changes."
    )
    add_dishes: list[NewDishInput] = Field(
        default_factory=list, description="New dishes. A menu has 4 to 8, all different."
    )


def _draft(ctx: Context, given: SaveBrandDraftInput, logo_file_id: UUID | None) -> BrandDraft:
    colors = equipment = complexity = None
    if given.colors is not None:
        colors = tuple(Color(color.hex, color.name) for color in given.colors)
    if given.equipment is not None:
        equipment = tuple(Choice(item.value, item.description) for item in given.equipment)
    if given.complexity is not None:
        complexity = Complexity(given.complexity.level, given.complexity.reason)
    techniques = tuple(given.techniques) if given.techniques is not None else None
    return BrandDraft(
        identity=Identity(
            name=given.detail("name", given.name),
            story=given.detail("story", given.story),
            tone_of_voice=given.detail("tone_of_voice", given.tone_of_voice),
            colors=given.detail("colors", colors),
            typography=given.detail("typography", given.typography),
            logo_idea=given.detail("logo_idea", given.logo_idea),
            packaging_idea=given.detail("packaging_idea", given.packaging_idea),
        ),
        strategy=Strategy(
            target_customer=given.detail("target_customer", given.target_customer),
            positioning=given.detail("positioning", given.positioning),
            value_proposition=given.detail("value_proposition", given.value_proposition),
        ),
        production=Production(
            equipment=given.detail("equipment", equipment),
            techniques=given.detail("techniques", techniques),
            complexity=given.detail("complexity", complexity),
        ),
        remove_dishes=tuple(given.remove_dishes),
        change_dishes=tuple(
            (dish.dish, DishUpdate(name=dish.detail("new_name", dish.new_name), **dish.details()))
            for dish in given.change_dishes
        ),
        add_dishes=tuple(
            Dish(
                id=ctx.ids.new_id(),
                name=Detail(dish.name, is_estimate="name" not in dish.stated),
                **dish.details(),
            )
            for dish in given.add_dishes
        ),
        logo_file_id=logo_file_id,
    )


async def _save_brand_draft(
    ctx: Context, scope: ActionScope, given: SaveBrandDraftInput
) -> Mapping[str, Any]:
    await BrandRepository(ctx.session).get_to_change(scope.brand_id, creator_id=scope.creator_id)
    logo = given.logo
    logo_file_id = await logo_with_number(ctx, scope, logo.source, logo.number) if logo else None
    brand = await save_brand_draft(
        ctx,
        scope.brand_id,
        _draft(ctx, given, logo_file_id),
        creator_id=scope.creator_id,
        actor=ActorType.AGENT,
    )
    return await _saved(ctx, brand, desired_earnings=earnings_for_ai(brand))


class SetDesiredEarningsInput(ActionInput):
    amount: Euros | None = Field(
        None,
        description="Euros per dish sold, such as 1.5. Exactly what the creator said, never "
        "your suggestion. 0 is a valid answer.",
    )
    not_sure: bool = Field(
        False, description="True, without an amount, if the creator does not know."
    )
    dish: str | None = Field(
        None,
        description="The name of a dish, only if the answer is for that dish alone. Leave it "
        "out for the whole menu.",
    )

    @model_validator(mode="after")
    def _one_answer(self) -> Self:
        if (self.amount is None) is not self.not_sure:
            raise ValueError("Send either an amount or not_sure, and not both")
        return self


async def _set_desired_earnings(
    ctx: Context, scope: ActionScope, given: SetDesiredEarningsInput
) -> Mapping[str, Any]:
    brand = await set_desired_earnings(
        ctx,
        scope.brand_id,
        DesiredEarnings(_money(given.amount) if given.amount is not None else None),
        dish_name=given.dish,
        creator_id=scope.creator_id,
        actor=ActorType.AGENT,
    )
    return await _saved(ctx, brand, desired_earnings=earnings_for_ai(brand))


class SaveRecipeInput(ActionInput):
    name: str = Field(
        description="What the recipe is called, up to 100 characters. The name of a saved recipe "
        "changes that one."
    )
    source: Literal["message", "file"] | None = Field(
        None,
        description="Where the creator gave the recipe. Leave it out only to change a recipe that "
        "is already saved.",
    )
    file_number: int | None = Field(None, description="Only with `file`: the number of the file.")
    starts_with: str | None = Field(
        None,
        min_length=1,
        description="The first five to ten words of the recipe, copied exactly. Only if the "
        "message or the file has something else before it, or if it is in an earlier message.",
    )
    ends_with: str | None = Field(
        None,
        min_length=1,
        description="The last five to ten words of the recipe, copied exactly. Only if the "
        "message or the file has something else after it, or if it is in an earlier message.",
    )
    transcription: str | None = Field(
        None,
        description="Only if the file is an image or a scanned document: every word of the "
        "recipe, exactly as it is written, without correcting or translating it.",
    )
    adapted_text: str | None = Field(
        None,
        description="Your version of the recipe, for example so that it travels well. Only if the "
        "creator wants one. It never replaces the original.",
    )
    dish: str | None = Field(
        None, description="The name of the dish on the menu that is made with this recipe."
    )

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if (self.file_number is not None) is not (self.source == "file"):
            raise ValueError("file_number goes with the source file, and only with it")
        if self.transcription is not None and self.source != "file":
            raise ValueError("transcription is only for files")
        if self.source is None and (self.starts_with or self.ends_with):
            raise ValueError("starts_with and ends_with need a source")
        for words in (self.starts_with, self.ends_with):
            if words is not None and not words.strip():
                raise ValueError("starts_with and ends_with cannot be blank")
        return self


async def _save_recipe(
    ctx: Context, scope: ActionScope, given: SaveRecipeInput
) -> Mapping[str, Any]:
    await BrandRepository(ctx.session).get_to_change(scope.brand_id, creator_id=scope.creator_id)
    part = RecipePart(starts_with=given.starts_with, ends_with=given.ends_with)
    original = None
    if given.file_number is not None:
        original = await original_from_file(
            ctx,
            scope.conversation_id,
            given.file_number,
            part,
            transcription=given.transcription,
            creator_id=scope.creator_id,
        )
    elif given.source is not None:
        original = original_from_messages(scope.messages, part)
    brand = await save_recipe(
        ctx,
        scope.brand_id,
        given.name,
        original,
        adapted_text=given.adapted_text,
        dish_name=given.dish,
        creator_id=scope.creator_id,
        actor=ActorType.AGENT,
    )
    return await _saved(ctx, brand, recipes=recipes_for_ai(brand))


async def _saved(ctx: Context, brand: Brand, **shown: Any) -> dict[str, Any]:
    """Every action ends by saying what is still missing (FR-8)."""
    audience_answered = await partners.has_answered_audience(ctx, brand.creator_id)
    return {
        "saved": True,
        "version": await BrandRepository(ctx.session).last_version_number(brand.id),
        **shown,
        "still_missing": missing_for_ai(brand, audience_answered=audience_answered),
    }


AGENT_ACTIONS: tuple[AgentAction[Any], ...] = (
    AgentAction(
        name="save_restaurant_concept",
        description=(
            "Saves what is known about the creator's restaurant concept. Call it before "
            "replying, as soon as the cuisine or the food format is known, and again whenever "
            "something changes. A cuisine or a format must be known. What you leave out keeps "
            "its saved value. It returns the saved concept and what is still missing."
        ),
        input_type=SaveRestaurantConceptInput,
        approval=ApprovalLevel.AUTO,
        run=_save_restaurant_concept,
    ),
    AgentAction(
        name="save_brand_draft",
        description=(
            "Saves any part of the brand: identity, logo, strategy, production and dishes. Send "
            "only what is new or changes; what you leave out keeps its saved value. It saves "
            "everything or, if something is wrong, nothing. The cuisine, food format, summary "
            "and city go in `save_restaurant_concept`. It returns the version "
            "number, the prices and desired earnings, and what is still missing."
        ),
        input_type=SaveBrandDraftInput,
        approval=ApprovalLevel.AUTO,
        run=_save_brand_draft,
    ),
    AgentAction(
        name="set_desired_earnings",
        description=(
            "Saves how much the creator would like to earn per dish sold: an amount or that "
            "they are not sure. It applies to the whole menu, except dishes with their own "
            "amount, which keep it. For one dish, send its name; there, `not_sure` removes its "
            "own amount and the one for the menu applies again. It returns the amount for each "
            "dish, the percentage of its price and what is still missing."
        ),
        input_type=SetDesiredEarningsInput,
        approval=ApprovalLevel.AUTO,
        run=_set_desired_earnings,
    ),
    AgentAction(
        name="save_recipe",
        description=(
            "Saves a recipe that the creator gave in a message or a file, and links it to its "
            "dish. You only say where it is: Melio copies the original word for word, and it "
            "never changes. Without `starts_with` and `ends_with`, it keeps the whole file or, "
            "with `message`, the creator's whole latest message. If the recipe is in an earlier "
            "message, always send both. Call it once for each recipe. The dish must be on the "
            "menu already, so save the menu first. It returns all the saved recipes and what is "
            "still missing."
        ),
        input_type=SaveRecipeInput,
        approval=ApprovalLevel.AUTO,
        run=_save_recipe,
    ),
)
