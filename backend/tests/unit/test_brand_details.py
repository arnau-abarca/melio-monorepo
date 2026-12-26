"""Identity, strategy and production (task 3.1)."""

from typing import Any

import pytest

from melio.kernel.errors import ConflictError, ValidationFailedError
from melio.modules.brands.domain.brand import BrandStatus
from melio.modules.brands.domain.catalog import Choice, Equipment, choose
from melio.modules.brands.domain.details import (
    Color,
    Complexity,
    ComplexityLevel,
    Detail,
    Identity,
    Production,
    Strategy,
)
from tests.unit.test_brand import make


def said[T](value: T) -> Detail[T]:
    return Detail(value, is_estimate=False)


def estimated[T](value: T) -> Detail[T]:
    return Detail(value, is_estimate=True)


def test_details_are_filled_in_little_by_little() -> None:
    brand = make()
    assert (brand.identity, brand.strategy, brand.production) == (
        Identity(), Strategy(), Production(),
    )  # fmt: skip
    assert brand.update_details(
        identity=Identity(name=said(" Opa  Güey "), story=estimated("One.\n\nTwo.\n"))
    )
    assert brand.update_details(
        identity=Identity(tone_of_voice=estimated("Cheeky")),
        strategy=Strategy(positioning=estimated("Fun and quick")),
    )
    assert brand.identity == Identity(
        name=said("Opa Güey"), story=estimated("One.\n\nTwo."), tone_of_voice=estimated("Cheeky")
    )
    assert brand.strategy == Strategy(positioning=estimated("Fun and quick"))
    assert not brand.update_details(identity=Identity(name=said("Opa Güey")))
    assert not brand.update_details()


def test_each_value_says_whether_it_is_an_estimate() -> None:
    brand = make()
    brand.update_details(identity=Identity(name=estimated("Opa")))
    # The creator confirms the name that the agent proposed.
    assert brand.update_details(identity=Identity(name=said("Opa")))
    assert brand.identity.name == said("Opa")


def test_equipment_only_comes_from_the_list() -> None:
    with pytest.raises(ValidationFailedError) as error:
        choose(Equipment, "spaceship")
    assert error.value.code == "not_in_list"
    fryer = Choice(Equipment.FRYER)
    smoker = Choice(Equipment.OTHER, "Smoker")
    tandoor = Choice(Equipment.OTHER, "Tandoor")
    production = Production(equipment=estimated((fryer, smoker, fryer, tandoor)))
    assert production.equipment == estimated((fryer, smoker, tandoor))


@pytest.mark.parametrize("reason", ["", "  "])
def test_complexity_always_has_a_reason(reason: str) -> None:
    with pytest.raises(ValidationFailedError) as error:
        Complexity(ComplexityLevel.HIGH, reason)
    assert error.value.details == {"field": "complexity_reason"}
    assert Complexity(ComplexityLevel.LOW, " Few  steps ").reason == "Few steps"


def test_colors() -> None:
    pink = Color("#ff00aa", " Hot pink ")
    assert (pink.hex, pink.name) == ("#FF00AA", "Hot pink")
    assert Identity(colors=said((pink, Color("#FF00AA", "Hot pink")))).colors == said((pink,))
    for wrong in ("pink", "#FFF", "#GG0000", "#FF00AA\n"):
        with pytest.raises(ValidationFailedError):
            Color(wrong)


@pytest.mark.parametrize(
    ("group", "fields"),
    [
        (Identity, {"name": " "}),
        (Identity, {"name": "x" * 101}),
        (Identity, {"story": "x" * 2001}),
        (Identity, {"colors": ()}),
        (Identity, {"colors": tuple(Color(f"#00000{n}") for n in range(7))}),
        (Identity, {"logo_idea": " "}),
        (Identity, {"packaging_idea": "x" * 1001}),
        (Strategy, {"positioning": ""}),
        (Strategy, {"value_proposition": "x" * 1001}),
        (Production, {"equipment": ()}),
        (Production, {"techniques": ()}),
        (Production, {"techniques": ("fry", " ")}),
    ],
)
def test_wrong_values_are_rejected(group: Any, fields: dict[str, Any]) -> None:
    [(name, value)] = fields.items()
    with pytest.raises(ValidationFailedError) as error:
        group(**{name: estimated(value)})
    assert error.value.details == {"field": name}


def test_techniques_do_not_repeat() -> None:
    production = Production(techniques=estimated(("Deep frying", "grilling", "deep  frying")))
    assert production.techniques is not None
    assert len(production.techniques.value) == 2


def test_a_confirmed_brand_keeps_its_details() -> None:
    brand = make()
    brand.status = BrandStatus.CONFIRMED
    with pytest.raises(ConflictError):
        brand.update_details(identity=Identity(name=said("Opa")))
    assert brand.identity == Identity()
