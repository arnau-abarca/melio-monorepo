"""Request and response shapes that several modules share."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field

from melio.kernel.cities import City, Market


class RequestModel(BaseModel):
    """Refuses anything the request does not define."""

    model_config = ConfigDict(extra="forbid")


class CityOut(BaseModel):
    as_written: str = Field(description="As the creator wrote it", examples=["bcn"])
    standard: str = Field(
        description="The same for every way of writing it", examples=["Barcelona"]
    )
    market: Market = Field(description="Only a label. Any city is accepted.")

    @classmethod
    def from_domain(cls, city: City) -> Self:
        return cls(as_written=city.as_written, standard=city.standard, market=city.market)
