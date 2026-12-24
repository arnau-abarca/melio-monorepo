"""City names and markets (task 1.8)."""

import pytest

from melio.kernel.cities import City, Market
from melio.kernel.errors import ValidationFailedError


@pytest.mark.parametrize(
    "text",
    ["Barcelona", "barcelona ", "BARCELONA", "BCN", "bcn", "Barna", "Barcelona, Spain",
     "Barcelona, España", "Barcelona.", "Barcelona, Catalunya, Spain", "Barcelona (Spain)",
     "Barcelona Spain", "Barcelona, Barcelona, Spain", "BCN (Catalunya)"],
)  # fmt: skip
def test_ways_of_writing_barcelona(text: str) -> None:
    city = City.from_text(text)
    assert city.as_written == text
    assert city.standard == "Barcelona"
    assert city.market is Market.BARCELONA


@pytest.mark.parametrize("text", ["Madrid", " madrid", "MADRID", "MAD", "Madrid capital"])
def test_ways_of_writing_madrid(text: str) -> None:
    city = City.from_text(text)
    assert city.standard == "Madrid"
    assert city.market is Market.MADRID


@pytest.mark.parametrize(
    ("text", "standard"),
    [
        ("Valencia", "Valencia"),
        ("València", "Valencia"),
        ("malaga", "Málaga"),
        ("Badalona", "Badalona"),
        ("hospitalet", "L'Hospitalet de Llobregat"),
        ("  palma   DE mallorca ", "Palma de Mallorca"),
        ("sant joan d\u2019alacant", "Sant Joan d'Alacant"),
        ("vitoria-gasteiz", "Vitoria-Gasteiz"),
        ("la coruña", "La Coruña"),
        ("são paulo", "São Paulo"),
        ("東京", "東京"),
        ("Barcelona, Venezuela", "Barcelona, Venezuela"),
        ("Port of Spain", "Port Of Spain"),
        ("Donostia/San Sebastián", "Donostia/San Sebastián"),
        ("St. Gallen", "St. Gallen"),
        ("Sitges 08870", "Sitges 08870"),
    ],
)
def test_any_other_city_keeps_its_specific_name(text: str, standard: str) -> None:
    city = City.from_text(text)
    assert city.as_written == text
    assert city.standard == standard
    assert city.market is Market.OTHER


@pytest.mark.parametrize(
    "text",
    ["", "   ", "...", "08001", "ana@example.com", "@ana.eats", "ana\uff20example.com",
     "https://instagram.com/ana", "www.ana.cat", "tiktok.com/ana", "Barcelona 612 345 678"],
)  # fmt: skip
def test_text_without_a_name_is_rejected(text: str) -> None:
    with pytest.raises(ValidationFailedError) as error:
        City.from_text(text)
    assert error.value.code == "invalid_city"
