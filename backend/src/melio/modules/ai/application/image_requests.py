"""What we ask the image generator for, written from the brand (task 5.8).

A simple first version: how good the images are is tuned in a separate spec.

The creator's name, email and social account can never be here, because a `Brand` does not have
them (FR-4). The brand story is left out too: it is where personal details are most likely.
"""

from uuid import UUID

from melio.modules import brands
from melio.modules.ai.domain.images import ImageKind
from melio.modules.ai.ports import ImageRequest, ImageShape

# So that the creator chooses between different logos and not three copies of the same one.
_LOGO_STYLES = (
    "Follow the logo idea closely, with the name and a drawing.",
    "Make a compact badge, with the name inside a simple shape.",
    "Make the lettering of the name the main element, with only a small drawing.",
)
_PHOTO = "Realistic, appetizing food photography. No text, no letters, no logos and no people."


def logo_request(brand: brands.Brand, option: int) -> ImageRequest:
    """`option` starts at 0. After the last style it starts again."""
    name = brand.identity.name
    text = f'The only text is "{name.value}", spelled exactly like that.' if name else "No text."
    return ImageRequest(
        prompt=_prompt(
            "Design the logo of a food delivery brand.",
            _about(brand, logo=True),
            f"{_LOGO_STYLES[option % len(_LOGO_STYLES)]} Flat, clean and readable at a small "
            f"size. {text}",
        ),
        shape=ImageShape.SQUARE,
        transparent_background=True,
    )


def photo_request(
    brand: brands.Brand, kind: ImageKind, dish_id: UUID | None = None
) -> ImageRequest | None:
    """Everything except logos. Nothing if the brand no longer has what the image is of."""
    details = _about(brand)
    match kind:
        case ImageKind.MAIN:
            task = "Make the main photo of a food delivery brand, with some of its dishes together."
            details["Dishes"] = "; ".join(dish.name.value for dish in brand.dishes)
        case ImageKind.PACKAGING:
            idea = brand.identity.packaging_idea
            if idea is None:
                return None
            task = "Make a photo of the delivery packaging of a food brand, closed and on a table."
            details["Packaging"] = idea.value
        case ImageKind.DISH:
            dish = next((dish for dish in brand.dishes if dish.id == dish_id), None)
            if dish is None:
                return None
            task = "Make the photo of one dish for a delivery menu. Show only this dish."
            details["Dish"] = dish.name.value
            if dish.description is not None:
                details["Description"] = dish.description.value
            if dish.main_ingredients is not None:
                details["Ingredients"] = ", ".join(dish.main_ingredients.value)
        case ImageKind.LOGO:
            raise ValueError("A logo is not a photo")
    return ImageRequest(prompt=_prompt(task, details, _PHOTO), shape=ImageShape.LANDSCAPE)


def _about(brand: brands.Brand, *, logo: bool = False) -> dict[str, str]:
    identity = brand.identity
    known: dict[str, str] = {}
    if logo and identity.name is not None:  # in a photo it would invite the model to write it
        known["Name"] = identity.name.value
    if brand.summary is not None:
        known["Concept"] = brand.summary
    if identity.tone_of_voice is not None:
        known["Personality"] = identity.tone_of_voice.value
    if identity.colors is not None:
        known["Colors"] = ", ".join(
            f"{color.name} {color.hex}" if color.name else color.hex
            for color in identity.colors.value
        )
    if logo and identity.typography is not None:
        known["Typography"] = identity.typography.value
    if logo and identity.logo_idea is not None:
        known["Logo idea"] = identity.logo_idea.value
    return known


def _prompt(task: str, details: dict[str, str], rules: str) -> str:
    # The rules go last, so that nothing written in the brand comes after them.
    lines = [f"- {label}: {' '.join(value.split())}" for label, value in details.items() if value]
    return "\n".join([task, "", "About it:", *lines, "", rules])
