"""The brand actions offered to the AI agent (task 2.11).

They use the same use cases as people do. The creator's own words come from our code, so
the model can never reword them (FR-11).
"""

from collections.abc import Mapping
from dataclasses import asdict
from typing import Any

from pydantic import Field

from melio.infra.agent_actions import ActionInput, ActionScope, AgentAction, ApprovalLevel
from melio.infra.context import Context
from melio.kernel.events import ActorType
from melio.kernel.languages import Language
from melio.modules.brands.application.concept import (
    BrandForAi,
    ConceptInput,
    save_restaurant_concept,
)
from melio.modules.brands.domain.catalog import Cuisine, FoodFormat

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
    return {"saved": True, "concept": asdict(BrandForAi.of(brand))}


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
)
