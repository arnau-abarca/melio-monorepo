"""The socket for keeping files (task 4.1). Nothing here belongs to a vendor."""

from typing import Protocol


class FileStorage(Protocol):
    """Keeps contents under a name that we choose, never one that a creator gave."""

    async def save(self, content: bytes) -> str:
        """Returns the location, which is what `read` and `delete` need."""
        ...

    async def read(self, location: str) -> bytes: ...

    async def delete(self, location: str) -> None:
        """Safe to repeat: nothing happens if it is already gone."""
        ...
