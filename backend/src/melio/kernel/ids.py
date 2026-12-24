"""Record IDs (task 1.7): UUIDv7, which sort by creation time."""

import uuid
from typing import Protocol


class IdGenerator(Protocol):
    def new_id(self) -> uuid.UUID: ...


class Uuid7IdGenerator:
    """IDs created by one process always increase, even within the same millisecond."""

    def new_id(self) -> uuid.UUID:
        return uuid.uuid7()
