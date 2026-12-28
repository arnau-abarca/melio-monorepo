"""The brand: its restaurant concept (task 2.2), details and menu (tasks 3.1 to 3.4)."""

from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Self
from uuid import UUID

from melio.kernel.cities import City, Market
from melio.kernel.errors import ConflictError, NotFoundError
from melio.kernel.money import Money
from melio.modules.brands.domain.catalog import Choice, Cuisine, FoodFormat
from melio.modules.brands.domain.checks import invalid
from melio.modules.brands.domain.details import Identity, Production, Strategy, merged
from melio.modules.brands.domain.menu import (
    MAX_DISHES,
    MIN_DISHES,
    DesiredEarnings,
    Dish,
    DishUpdate,
    average_price,
    percentage_of_price,
)
from melio.modules.brands.domain.recipe import MAX_RECIPES, Recipe


class BrandStatus(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"


@dataclass(frozen=True, slots=True, kw_only=True)
class ConceptUpdate:
    """What is known about the concept after a message. Empty means "nothing new".

    The two cuisines go together: a new main cuisine without a secondary one means the
    idea is no longer a fusion.
    """

    original_words: str
    main_cuisine: Choice[Cuisine] | None = None
    secondary_cuisine: Choice[Cuisine] | None = None
    food_format: Choice[FoodFormat] | None = None
    summary: str | None = None
    city: City | None = None


def _same(one: Choice[Cuisine], two: Choice[Cuisine]) -> bool:
    # Two different "other" cuisines can still be a fusion.
    return one.value is two.value and (
        (one.description or "").casefold() == (two.description or "").casefold()
    )


@dataclass(slots=True, kw_only=True)
class Brand:
    id: UUID
    creator_id: UUID
    status: BrandStatus = BrandStatus.DRAFT
    main_cuisine: Choice[Cuisine] | None = None
    secondary_cuisine: Choice[Cuisine] | None = None
    food_format: Choice[FoodFormat] | None = None
    summary: str | None = None
    # Everything the creator said about the concept, oldest first. Never removed.
    original_words: tuple[str, ...] = ()
    # The city given for the brand or, if there is none, the one in the creator's profile.
    city: City | None = None
    city_from_profile: bool = True
    identity: Identity = field(default_factory=Identity)
    strategy: Strategy = field(default_factory=Strategy)
    production: Production = field(default_factory=Production)
    dishes: tuple[Dish, ...] = ()  # in the order of the menu
    recipes: tuple[Recipe, ...] = ()  # in the order in which they were saved
    desired_earnings: DesiredEarnings | None = None  # None: not asked yet
    logo_file_id: UUID | None = None  # chosen by the creator (task 5.12)
    # The brand can still change afterwards, and it stays accepted.
    concept_accepted_at: datetime | None = None
    created_at: datetime

    @classmethod
    def create(
        cls, *, id: UUID, creator_id: UUID, profile_city: City | None, now: datetime
    ) -> Self:
        return cls(id=id, creator_id=creator_id, city=profile_city, created_at=now)

    @property
    def market(self) -> Market | None:
        """Always worked out from the city. The specific city is what we keep."""
        return self.city.market if self.city else None

    @property
    def is_confirmed(self) -> bool:
        return self.status is BrandStatus.CONFIRMED

    @property
    def is_fusion(self) -> bool:
        return self.secondary_cuisine is not None

    @property
    def missing_from_concept(self) -> tuple[str, ...]:
        """What the restaurant concept still needs, most important first."""
        needed = {
            "main_cuisine": self.main_cuisine,
            "food_format": self.food_format,
            "city": self.city,
            "summary": self.summary,
        }
        return tuple(name for name, value in needed.items() if value is None)

    def update_concept(self, update: ConceptUpdate) -> bool:
        """Returns whether the cuisine or the format changed. A wrong update changes nothing."""
        self.check_editable()
        words = update.original_words.strip()
        if not words:
            raise invalid(
                "original_words_required", "The creator's words are required", "original_words"
            )
        main = update.main_cuisine or self.main_cuisine
        secondary = update.secondary_cuisine
        if update.main_cuisine is None and secondary is None:
            secondary = self.secondary_cuisine
        food_format = update.food_format or self.food_format
        if main is None and secondary is not None:
            raise invalid(
                "main_cuisine_required", "A fusion needs a main cuisine first", "main_cuisine"
            )
        if main is not None and secondary is not None and _same(main, secondary):
            raise invalid(
                "cuisine_repeated",
                "The secondary cuisine cannot repeat the main one",
                "secondary_cuisine",
            )
        if main is None and food_format is None:
            raise invalid("concept_unknown", "A cuisine or a food format is needed", "main_cuisine")
        summary = " ".join((update.summary or "").split()) or self.summary
        if summary is not None and len(summary) > 300:
            raise invalid(
                "summary_too_long", "The summary must be one sentence, up to 300 characters",
                "summary",
            )  # fmt: skip

        city = update.city
        if city is not None and max(len(city.as_written), len(city.standard)) > 100:
            raise invalid("city_too_long", "The city has at most 100 characters", "city")

        before = (self.main_cuisine, self.secondary_cuisine, self.food_format)
        self.main_cuisine, self.secondary_cuisine, self.food_format = main, secondary, food_format
        self.summary = summary
        if words not in self.original_words:
            self.original_words = (*self.original_words, words)
        if city is not None:
            self.city, self.city_from_profile = city, False
        return before != (main, secondary, food_format)

    def update_details(
        self,
        *,
        identity: Identity | None = None,
        strategy: Strategy | None = None,
        production: Production | None = None,
    ) -> bool:
        """Returns whether anything changed. What an update leaves out stays as it was."""
        self.check_editable()
        before = (self.identity, self.strategy, self.production)
        self.identity = merged(self.identity, identity) if identity else self.identity
        self.strategy = merged(self.strategy, strategy) if strategy else self.strategy
        self.production = merged(self.production, production) if production else self.production
        return before != (self.identity, self.strategy, self.production)

    @property
    def missing_dishes(self) -> int:
        """How many the menu still needs."""
        return max(0, MIN_DISHES - len(self.dishes))

    @property
    def average_dish_price(self) -> Money | None:
        """Never typed in or stored by itself. None if no dish has a price."""
        return average_price(self.dishes)

    def add_dish(self, dish: Dish) -> None:
        self.check_editable()
        if len(self.dishes) >= MAX_DISHES:
            raise invalid("menu_full", f"A menu has at most {MAX_DISHES} dishes", "dishes")
        self._check_dish_name(dish)
        self.dishes = (*self.dishes, dish)

    def change_dish(self, dish_id: UUID, update: DishUpdate) -> bool:
        """Returns whether anything changed."""
        current = self.dish(dish_id)
        return self._replace_dish(merged(current, update))

    def remove_dish(self, dish_id: UUID) -> None:
        self.check_editable()
        removed = self.dish(dish_id)
        self.dishes = tuple(dish for dish in self.dishes if dish is not removed)
        # The recipe belongs to the creator, so it stays without a dish.
        self.recipes = tuple(
            replace(recipe, dish_id=None) if recipe.dish_id == dish_id else recipe
            for recipe in self.recipes
        )

    def dish(self, dish_id: UUID) -> Dish:
        for dish in self.dishes:
            if dish.id == dish_id:
                return dish
        raise NotFoundError("This dish is not in the menu", code="dish_not_found")

    def dish_named(self, name: str) -> Dish:
        """Capital letters and extra spaces do not matter."""
        wanted = " ".join(name.split()).casefold()
        for dish in self.dishes:
            if dish.name.value.casefold() == wanted:
                return dish
        raise NotFoundError(
            "No dish in the menu has this name",
            code="dish_not_found",
            details={"dish": name, "menu": [dish.name.value for dish in self.dishes]},
        )

    def add_recipe(self, recipe: Recipe) -> None:
        self.check_editable()
        if len(self.recipes) >= MAX_RECIPES:
            raise invalid("too_many_recipes", f"A brand has at most {MAX_RECIPES} recipes", "name")
        if self.recipe_named(recipe.name) is not None:
            raise invalid("recipe_repeated", "There is already a recipe with this name", "name")
        self._check_recipe_dish(recipe.dish_id)
        self.recipes = (*self.recipes, recipe)

    def change_recipe(
        self, recipe_id: UUID, *, adapted_text: str | None = None, dish_id: UUID | None = None
    ) -> None:
        """Only its adapted version and its dish. The original never changes (FR-14)."""
        self.check_editable()
        self._check_recipe_dish(dish_id)
        if all(recipe.id != recipe_id for recipe in self.recipes):
            raise NotFoundError("This recipe does not exist", code="recipe_not_found")
        self.recipes = tuple(
            replace(
                recipe,
                adapted_text=recipe.adapted_text if adapted_text is None else adapted_text,
                dish_id=recipe.dish_id if dish_id is None else dish_id,
            )
            if recipe.id == recipe_id
            else recipe
            for recipe in self.recipes
        )

    def recipe_named(self, name: str) -> Recipe | None:
        """Capital letters and extra spaces do not matter."""
        wanted = " ".join(name.split()).casefold()
        return next((r for r in self.recipes if r.name.casefold() == wanted), None)

    def _check_recipe_dish(self, dish_id: UUID | None) -> None:
        if dish_id is not None:
            self.dish(dish_id)  # it must be on the menu

    def set_desired_earnings(self, answer: DesiredEarnings) -> bool:
        """For the whole menu. Dishes with their own amount keep it (FR-20)."""
        self.check_editable()
        changed = answer != self.desired_earnings
        self.desired_earnings = answer
        return changed

    def set_dish_earnings(self, dish_id: UUID, amount: Money | None) -> bool:
        """For one dish. Without an amount, the one for the menu applies again."""
        return self._replace_dish(replace(self.dish(dish_id), own_earnings=amount))

    def earnings_for(self, dish: Dish) -> Money | None:
        """What applies to a dish: its own amount or, if it has none, the one for the menu."""
        if dish.own_earnings is not None:
            return dish.own_earnings
        return self.desired_earnings.amount if self.desired_earnings else None

    def earnings_percentage(self, dish: Dish) -> Decimal | None:
        """Of the current price (FR-21)."""
        return percentage_of_price(self.earnings_for(dish), dish)

    def _replace_dish(self, new: Dish) -> bool:
        self.check_editable()
        self._check_dish_name(new)
        before = self.dishes
        self.dishes = tuple(new if dish.id == new.id else dish for dish in before)
        return before != self.dishes

    def _check_dish_name(self, new: Dish) -> None:
        name = new.name.value.casefold()
        if any(d.id != new.id and d.name.value.casefold() == name for d in self.dishes):
            raise invalid(
                "dish_repeated", "The menu already has a dish with this name", "dish_name"
            )

    def choose_logo(self, file_id: UUID) -> None:
        """The caller checks first that the file can be the logo of this brand."""
        self.check_editable()
        self.logo_file_id = file_id

    def accept_concept(self, now: datetime) -> None:
        """The caller checks first that nothing is missing. The first date is kept."""
        self.check_editable()
        if self.concept_accepted_at is None:
            self.concept_accepted_at = now

    def confirm(self) -> None:
        """The caller checks first that nothing is missing. From now on it cannot change."""
        self.check_editable()
        self.status = BrandStatus.CONFIRMED

    def follow_profile_city(self, profile_city: City | None) -> None:
        """The creator corrected their profile. A city given for the brand itself wins."""
        if self.status is BrandStatus.DRAFT and self.city_from_profile:
            self.city = profile_city

    def check_editable(self) -> None:
        if self.status is not BrandStatus.DRAFT:
            raise ConflictError("A confirmed brand cannot be changed", code="brand_confirmed")
