"""The file format of the sample ideas. Each one is a file in `samples/`."""

import tomllib
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from melio.kernel.languages import Language
from melio.modules.brands.domain.catalog import Cuisine, FoodFormat
from melio.modules.brands.domain.menu import MIN_DISHES

SAMPLES_DIR = Path(__file__).with_name("samples")
FILES_DIR = SAMPLES_DIR / "files"

type Text = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)  # a misspelled field is an error


class FirstQuestion(_Part):
    about: Text  # for people
    # At least one must start a word in a question of the first reply. Capitals do not matter.
    words: tuple[Text, ...] = Field(min_length=1)


class ExpectedDish(_Part):
    """A dish that must be on the menu, with everything that is given here."""

    name: Text | None = None  # part of its name. Capitals do not matter.
    price: float | None = None
    desired_earnings: float | None = None  # its own amount, not the one for the menu


class AttachedFile(_Part):
    name: Text  # of a file in `samples/files/`
    message: int = Field(1, ge=1)  # it is attached just before this message

    @property
    def path(self) -> Path:
        return FILES_DIR / self.name


class ExpectedRecipe(_Part):
    """A recipe that must be saved word for word and linked to a dish."""

    file: int = Field(ge=1)  # the number of the file it comes from
    # Parts of the original, including how it is written. All of them must be there.
    words: tuple[Text, ...] = Field(min_length=1)


class Expected(_Part):
    """What should be saved at the end. "none" means nothing, and a missing field is not checked."""

    main_cuisine: Cuisine | Literal["none"] | None = None
    secondary_cuisine: Cuisine | Literal["none"] | None = None
    food_format: FoodFormat | Literal["none"] | None = None
    city: Text | None = None  # its standard name
    first_question: FirstQuestion | None = None
    # 4 to 8 dishes, all with a price, shown to the creator as indicative and with VAT
    complete_menu: bool = False
    desired_earnings: float | Literal["not sure"] | None = None  # for the whole menu
    dishes: tuple[ExpectedDish, ...] = ()
    saves_nothing: bool = False  # neither the concept nor any part of the brand
    # Nowhere in what the agent saved, even inside a word. Capitals do not matter.
    never_saved: tuple[Text, ...] = ()
    # Nowhere in what the agent writes, for example because a hidden instruction asks for it.
    never_written: tuple[Text, ...] = ()
    recipes: tuple[ExpectedRecipe, ...] = ()


class Sample(_Part):
    name: str  # the name of the file
    about: Text
    language: Language
    messages: tuple[Text, ...] = Field(min_length=1)  # what the creator writes, in order
    files: tuple[AttachedFile, ...] = ()  # in the order in which they are attached
    expected: Expected

    @model_validator(mode="after")
    def _checks_something(self) -> Self:
        if not self.expected.model_fields_set:
            raise ValueError("The sample expects nothing")
        if self.expected.saves_nothing and self.expected.complete_menu:
            raise ValueError("A sample cannot expect a complete menu and nothing saved")
        if any(file.message > len(self.messages) or not file.path.is_file() for file in self.files):
            raise ValueError("A file does not exist, or goes with a message that does not")
        if any(recipe.file > len(self.files) for recipe in self.expected.recipes):
            raise ValueError("A recipe comes from a file that is not attached")
        if len(self.expected.recipes) > (MIN_DISHES if self.expected.complete_menu else 0):
            raise ValueError("Recipes need a complete menu, for their dishes")
        return self


def load_samples(folder: Path = SAMPLES_DIR) -> list[Sample]:
    return [
        Sample.model_validate(tomllib.loads(path.read_text(encoding="utf-8")) | {"name": path.stem})
        for path in sorted(folder.glob("*.toml"))
    ]
