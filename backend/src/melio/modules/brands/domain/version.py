"""An earlier or current state of a brand, kept as it was (task 3.7, FR-19)."""

from dataclasses import dataclass
from datetime import datetime

from melio.kernel.events import ActorType
from melio.modules.brands.domain.brand import Brand


@dataclass(frozen=True, slots=True, kw_only=True)
class BrandVersion:
    number: int  # 1 is the first change to an empty brand
    brand: Brand  # a complete copy
    actor_type: ActorType  # who made the change
    created_at: datetime
