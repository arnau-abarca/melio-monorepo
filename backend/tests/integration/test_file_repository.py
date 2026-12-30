"""The record of a file, and the limits of a conversation (tasks 4.2 and 4.3)."""

from contextlib import AbstractAsyncContextManager
from uuid import UUID, uuid7

import pytest

from melio.infra.context import Context
from melio.integrations.storage.local import LocalFileStorage
from melio.kernel.errors import ConflictError, NotFoundError
from melio.modules.files.application import uploads
from melio.modules.files.domain import file as rules
from melio.modules.files.domain.file import CreatorFile, FileType, Problem, ReadAs
from melio.modules.files.infrastructure.repository import FileRepository
from tests.files import image, pdf

CREATOR, CONVERSATION = uuid7(), uuid7()


def unused() -> AbstractAsyncContextManager[Context]:
    raise AssertionError("Only for a file that cannot be stored")


async def attach(
    ctx: Context,
    storage: LocalFileStorage,
    content: bytes,
    name: str = "a",
    conversation_id: UUID = CONVERSATION,
) -> CreatorFile:
    checked = uploads.check_upload(name, content, rights_confirmed=True)
    stored = await uploads.store_upload(unused, storage, checked)
    return await uploads.add_file(ctx, stored, conversation_id=conversation_id, creator_id=CREATOR)


async def test_saves_and_loads(ctx: Context, storage: LocalFileStorage) -> None:
    photo = await attach(ctx, storage, image(), "logo.png")
    recipe = await attach(ctx, storage, pdf("Croquetas"), "recipe.pdf")
    broken = await attach(ctx, storage, b"%PDF-1.4", "broken.pdf")
    ctx.session.expire_all()  # read them again from the database
    repository = FileRepository(ctx.session)
    found = await repository.attached_to(CONVERSATION, creator_id=CREATOR)
    assert found == [photo, recipe, broken]
    assert await repository.get(recipe.id, creator_id=CREATOR) == recipe

    assert (photo.type, photo.read_as, photo.text) == (FileType.PNG, ReadAs.IMAGE, None)
    assert photo.copy_location is not None
    assert await storage.read(photo.location) == image()  # the original is always kept
    assert (recipe.name, recipe.read_as, recipe.text) == ("recipe.pdf", ReadAs.PDF, "Croquetas")
    assert recipe.rights_confirmed_at == ctx.clock.now()
    assert (broken.can_be_read, broken.problem) == (False, Problem.DAMAGED)
    assert await storage.read(broken.location) == b"%PDF-1.4"


async def test_another_creators_file_does_not_exist(
    ctx: Context, storage: LocalFileStorage
) -> None:
    file = await attach(ctx, storage, b"Hola")
    repository = FileRepository(ctx.session)
    for file_id, creator_id in ((file.id, uuid7()), (uuid7(), CREATOR)):
        with pytest.raises(NotFoundError):
            await repository.get(file_id, creator_id=creator_id)
    assert await repository.attached_to(CONVERSATION, creator_id=uuid7()) == []


async def test_at_most_10_files_in_a_conversation(ctx: Context, storage: LocalFileStorage) -> None:
    for number in range(10):
        await attach(ctx, storage, f"File {number}".encode())
    with pytest.raises(ConflictError) as caught:
        await attach(ctx, storage, b"File 11")
    assert caught.value.code == "too_many_files"
    await attach(ctx, storage, b"Another conversation", conversation_id=uuid7())


async def test_pdfs_that_do_not_fit_together(
    ctx: Context, storage: LocalFileStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Otherwise the provider would refuse the whole conversation from then on."""
    one, scanned = pdf("One"), pdf("")
    monkeypatch.setattr(rules, "MAX_PDF_SIZE_TOGETHER", len(one) + 10)
    assert (await attach(ctx, storage, one)).read_as is ReadAs.PDF
    second = await attach(ctx, storage, one)
    assert (second.read_as, second.text) == (ReadAs.TEXT, "One")
    assert (await attach(ctx, storage, scanned)).problem is Problem.TOO_LARGE
