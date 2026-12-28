"""Keeps files in a folder on this computer (task 4.1). Cloud storage comes at deployment."""

import asyncio
import re
from pathlib import Path
from uuid import uuid4

# Exactly the names that `save` makes, so a location can never lead out of the folder.
_LOCATION = re.compile(r"[0-9a-f]{32}")


class LocalFileStorage:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    async def save(self, content: bytes) -> str:
        location = uuid4().hex
        await asyncio.to_thread(self._write, self._path(location), content)
        return location

    async def read(self, location: str) -> bytes:
        return await asyncio.to_thread(self._path(location).read_bytes)

    async def delete(self, location: str) -> None:
        await asyncio.to_thread(self._path(location).unlink, missing_ok=True)

    def _write(self, path: Path, content: bytes) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:  # never over another file
            try:
                file.write(content)
                file.flush()
            except BaseException:  # such as a full disk: half a file is no use to anybody
                path.unlink(missing_ok=True)
                raise

    def _path(self, location: str) -> Path:
        if not _LOCATION.fullmatch(location):
            raise ValueError("Not a location of this storage")
        return self._folder / location
