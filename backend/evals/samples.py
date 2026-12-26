"""The file format of the sample ideas. Each one is a file in `samples/`."""

import tomllib
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from melio.kernel.languages import Language
from melio.modules.brands.domain.catalog import Cuisine, FoodFormat

SAMPLES_DIR = Path(__file__).with_name("samples")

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


class Expected(_Part):
    """What should be saved at the end. "none" means nothing, and a missing field is not checked."""

    main_cuisine: Cuisine | Literal["none"] | None = None
    secondary_cuisine: Cuisine | Literal["none"] | None = None
    food_format: FoodFormat | Literal["none"] | None = None
    city: Text | None = None  # its standard name
    first_question: FirstQuestion | None = None
    # 4 to 8 dishes, all with a price, shown to the creator as indicative and with VAT
    complete_menu: bool = False
    no_menu_yet: bool = False  # the menu is built together, not after one message
    no_look_yet: bool = False  # the look waits until the concept is agreed on
    logo_and_packaging: bool = False  # an idea of each is saved (FR-16b)
    desired_earnings: float | Literal["not sure"] | None = None  # for the whole menu
    dishes: tuple[ExpectedDish, ...] = ()
    saves_nothing: bool = False  # neither the concept nor any part of the brand
    # Nowhere in what the agent saved, even inside a word. Capitals do not matter.
    never_saved: tuple[Text, ...] = ()


class Sample(_Part):
    name: str  # the name of the file
    about: Text
    language: Language
    messages: tuple[Text, ...] = Field(min_length=1)  # what the creator writes, in order
    expected: Expected

    @model_validator(mode="after")
    def _checks_something(self) -> Self:
        if not self.expected.model_fields_set:
            raise ValueError("The sample expects nothing")
        if self.expected.saves_nothing and self.expected.complete_menu:
            raise ValueError("A sample cannot expect a complete menu and nothing saved")
        if self.expected.no_look_yet and self.expected.logo_and_packaging:
            raise ValueError("A sample cannot expect the look and no look")
        if self.expected.no_menu_yet and self.expected.complete_menu:
            raise ValueError("A sample cannot expect a complete menu and no menu")
        return self


def load_samples(folder: Path = SAMPLES_DIR) -> list[Sample]:
    return [
        Sample.model_validate(tomllib.loads(path.read_text(encoding="utf-8")) | {"name": path.stem})
        for path in sorted(folder.glob("*.toml"))
    ]
