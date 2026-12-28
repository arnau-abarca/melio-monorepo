"""Saving the creator's recipes (task 4.9, FR-14)."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from melio.infra.agent_actions import CreatorWords
from melio.infra.context import Context
from melio.kernel.errors import ConflictError, NotFoundError, ValidationFailedError
from melio.kernel.events import ActorType
from melio.modules import files
from melio.modules.brands.application.versions import save_change
from melio.modules.brands.domain.brand import Brand
from melio.modules.brands.domain.checks import invalid
from melio.modules.brands.domain.recipe import Recipe, RecipeSource, excerpt
from melio.modules.brands.infrastructure.repository import BrandRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class Original:
    """What the creator wrote, taken from its source by our code and never from the model."""

    text: str
    source: RecipeSource
    is_transcription: bool = False  # except here: the source is an image


@dataclass(frozen=True, slots=True, kw_only=True)
class RecipePart:
    """Where the recipe is, if its source has more than the recipe."""

    starts_with: str | None = None
    ends_with: str | None = None

    def of(self, text: str) -> str | None:
        return excerpt(text, starts_with=self.starts_with, ends_with=self.ends_with)


_NOT_FOUND = "These words are not there. Copy them exactly, or leave them out to keep everything"


def original_from_messages(messages: Sequence[CreatorWords], part: RecipePart) -> Original:
    """The last message or, if the recipe is marked by its words, the newest that has them."""
    marked = part.starts_with is not None or part.ends_with is not None
    for message in reversed(messages if marked else messages[-1:]):
        if (text := part.of(message.text)) is not None:
            return Original(text=text, source=RecipeSource(message_id=message.message_id))
    raise ValidationFailedError(
        _NOT_FOUND, code="recipe_text_not_found", details={"field": "starts_with"}
    )


async def original_from_file(
    ctx: Context,
    conversation_id: UUID,
    number: int,
    part: RecipePart,
    *,
    transcription: str | None,
    creator_id: UUID,
) -> Original:
    """`number` is the one that the agent sees: 1 is the first file of the conversation."""
    attached = await files.list_files(ctx, conversation_id, creator_id=creator_id)
    if not 1 <= number <= len(attached):
        raise NotFoundError(
            "There is no file with this number",
            code="file_not_found",
            details={"files": len(attached)},
        )
    file = attached[number - 1]
    source = RecipeSource(file_id=file.id)
    if not file.can_be_read:
        raise ConflictError("This file cannot be read", code="file_not_readable")
    if file.text is None:
        if transcription is None:
            raise invalid(
                "transcription_needed",
                "This file is an image, so send every word of the recipe in transcription",
                "transcription",
            )
        return Original(text=transcription, source=source, is_transcription=True)
    if transcription is not None:
        raise invalid(
            "transcription_not_needed",
            "The text of this file is already known, so leave transcription out",
            "transcription",
        )
    if (text := part.of(file.text)) is None:
        raise ValidationFailedError(
            _NOT_FOUND, code="recipe_text_not_found", details={"field": "starts_with"}
        )
    return Original(text=text, source=source)


async def save_recipe(
    ctx: Context,
    brand_id: UUID,
    name: str,
    original: Original | None,
    *,
    adapted_text: str | None = None,
    dish_name: str | None = None,
    creator_id: UUID,
    actor: ActorType,
) -> Brand:
    """A new recipe needs its original. One that is already saved only changes in the rest."""
    brand = await BrandRepository(ctx.session).get(brand_id, creator_id=creator_id)
    dish_id = brand.dish_named(dish_name).id if dish_name is not None else None
    saved = brand.recipe_named(name)
    if saved is not None:
        if original is not None and original.text != saved.original_text:
            raise ConflictError(
                "There is already a recipe with this name, and its original never changes. For "
                "another recipe, use another name",
                code="recipe_already_saved",
            )
        brand.change_recipe(saved.id, adapted_text=adapted_text, dish_id=dish_id)
    elif original is None:
        raise NotFoundError(
            "There is no recipe with this name",
            code="recipe_not_found",
            details={"recipes": [recipe.name for recipe in brand.recipes]},
        )
    else:
        brand.add_recipe(
            Recipe(
                id=ctx.ids.new_id(),
                name=name,
                original_text=original.text,
                is_transcription=original.is_transcription,
                source=original.source,
                adapted_text=adapted_text,
                dish_id=dish_id,
            )
        )
    await save_change(ctx.session, ctx.events, brand, actor=actor, now=ctx.clock.now())
    return brand
