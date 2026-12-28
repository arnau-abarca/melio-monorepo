"""Keeping files in a folder (task 4.1)."""

from pathlib import Path

import pytest

from melio.integrations.storage.local import LocalFileStorage


async def test_saves_reads_and_deletes(storage: LocalFileStorage) -> None:
    one, two = await storage.save(b"one"), await storage.save(b"two")
    assert one != two
    assert (await storage.read(one), await storage.read(two)) == (b"one", b"two")
    await storage.delete(one)
    await storage.delete(one)  # safe to repeat
    with pytest.raises(FileNotFoundError):
        await storage.read(one)
    assert await storage.read(two) == b"two"


@pytest.mark.parametrize("location", ["../x", "/etc/passwd", "x", "", f"{'a' * 32}\n", "A" * 32])
async def test_never_leaves_its_folder(
    storage: LocalFileStorage, tmp_path: Path, location: str
) -> None:
    (tmp_path / "x").write_bytes(b"secret")
    with pytest.raises(ValueError, match="Not a location"):
        await storage.read(location)
    with pytest.raises(ValueError, match="Not a location"):
        await storage.delete(location)
    assert (tmp_path / "x").exists()
