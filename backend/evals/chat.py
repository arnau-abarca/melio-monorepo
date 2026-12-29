"""A conversation with the agent in the terminal: `uv run python -m evals.chat`.

For trying the agent by hand (task 3.16) and the whole way from an idea to the confirmed brand
(tasks 5.15 and 6.13). It works like the application, with the local database and the same
background worker, so HQ can open the brand afterwards. The creator is an internal tester.
"""

import argparse
import asyncio
import contextlib
import logging
import readline  # noqa: F401 - lets `input` edit the line and recall earlier ones
import socket
import sys
import threading
from collections.abc import AsyncIterator, Coroutine, Sequence
from pathlib import Path
from typing import Any, Self
from uuid import UUID

import structlog

from evals.report import dollars, message_lines, recipe_lines, saved_lines
from melio.dev import create_sample_creator
from melio.infra.context import Context, context_opener
from melio.infra.settings import Settings, get_settings
from melio.kernel.cities import City
from melio.kernel.errors import DomainError
from melio.main import HOST, PORT, close_app, create_app
from melio.modules import ai, brands, files
from melio.modules.ai.agent import TurnEvent, TurnFailed
from melio.modules.ai.application.conversations import start_conversation
from melio.modules.ai.application.images import (
    BrandImage,
    choose_logo,
    images_of_brand,
    retry_image,
)
from melio.modules.ai.application.uploads import attach_file
from melio.modules.ai.domain.images import ImageProgress, ImageStatus
from melio.modules.ai.infrastructure.images import ImageJobRepository
from melio.modules.ai.prompts import CURRENT_VERSION, versions
from melio.modules.ai.turns import TurnRunner
from melio.modules.partners.application.profile import accept_privacy_notice, correct_profile
from melio.modules.partners.domain.creator import AudienceAnswer, FollowerRange, ProfileChanges

HELP = """\
/file and its path   attach a file that you have the rights to
/brand               what has been saved
/accept              accept the written concept: its images start (8 to 13, about $0.05 each)
/images              how the images are and where to open them
/logo 2              choose the logo number 2 made by Melio
/logo file 1         choose your attached file number 1 as the logo
/followers           answer how many followers you have: it shows what to write
/audience Madrid     answer in which city most of your audience is, or: /audience not sure
/confirm             confirm the brand. It cannot be changed afterwards
/retry               answer again after a failure
/retry 4             make again the image number 4 of the list, if it failed
/exit                finish"""


class BackgroundLoop:
    """Runs everything in another thread, so that the images go on while the person writes."""

    def __enter__(self) -> Self:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        return self

    def run[T](self, work: Coroutine[Any, Any, T]) -> T:
        future = asyncio.run_coroutine_threadsafe(work, self._loop)
        try:
            return future.result()
        except BaseException:  # such as Ctrl+C
            future.cancel()
            raise

    def __exit__(self, *_: object) -> None:
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join()
        self._loop.close()


class Chat:
    def __init__(self, settings: Settings, creator_id: UUID) -> None:
        self._settings = settings
        self._creator_id = creator_id
        self._app = create_app(settings)
        self._open_context = context_opener(self._app.state)
        self._turns: TurnRunner = self._app.state.turns
        self._conversation_id: UUID
        self.brand_id: UUID
        self._attached: list[str] = []
        self._attached_ids: list[UUID] = []
        self._announced: dict[UUID, ImageProgress] = {}

    async def start(self) -> None:
        async with self._open_context() as ctx:
            version = self._settings.privacy_notice_version
            await accept_privacy_notice(ctx, self._creator_id, version=version)
            started = (await start_conversation(ctx, self._creator_id)).conversation
        self._conversation_id, self.brand_id = started.id, started.brand_id
        await self._app.state.worker.start()

    async def say(self, text: str) -> None:
        await self._show(
            await self._turns.send_message(self._conversation_id, text, creator_id=self._creator_id)
        )

    async def attach(self, given: Path) -> str:
        """Returns what to tell the person."""
        try:
            content = await asyncio.to_thread(given.read_bytes)
        except OSError as error:
            return f"This file cannot be opened: {error.strerror}"
        file = await attach_file(
            self._open_context,
            self._app.state.storage,
            self._conversation_id,
            name=given.name,
            content=content,
            rights_confirmed=True,
            creator_id=self._creator_id,
        )
        self._attached_ids.append(file.id)
        result = f"cannot be read ({file.problem.value})" if file.problem else "attached"
        self._attached.append(f"  File {len(self._attached) + 1}: {file.name}, {result}")
        return f"{file.name}: {result}. The agent sees it with your next message."

    async def accept(self) -> str:
        async with self._open_context() as ctx:
            view = await brands.accept_concept(ctx, self.brand_id, creator_id=self._creator_id)
            count = len(await images_of_brand(ctx, view.brand.id))
        self._app.state.worker.wake()
        return (
            f"The concept is accepted, with {count} images. They take a minute or two: keep "
            "chatting, or press Enter to see the new ones"
        )

    async def choose_logo(self, given: str) -> str:
        """`2` is a logo made by Melio, and `file 1` an attached file."""
        *source, number = given.split() or [""]
        if not number.isdecimal() or source not in ([], ["file"]):
            return "Write /logo 2 or /logo file 1"
        async with self._open_context() as ctx:
            made = {
                image.logo_number: image.job.file_id
                for image in await images_of_brand(ctx, self.brand_id)
            }
            own = dict(enumerate(self._attached_ids, start=1))
            file_id = (own if source else made).get(int(number))
            if file_id is None:
                return "There is no finished logo or attached file with this number"
            view = await choose_logo(ctx, self.brand_id, file_id, creator_id=self._creator_id)
        return f"This is now the logo of the brand, in its version {view.version}"

    async def answer_followers(self, given: str) -> str:
        """The two questions about the audience are answered outside the conversation."""
        if given not in list(FollowerRange):
            return f"Write /followers and one of these: {', '.join(FollowerRange)}"
        async with self._open_context() as ctx:
            answer: ProfileChanges = {"follower_range": FollowerRange(given)}
            await correct_profile(ctx, self._creator_id, answer)
        return f"Your follower range is saved: {given}"

    async def answer_audience(self, given: str) -> str:
        if not given:
            return "Write /audience and a city, or /audience not sure"
        city = None if given.casefold() == "not sure" else City.from_text(given)
        async with self._open_context() as ctx:
            await correct_profile(ctx, self._creator_id, {"main_audience": AudienceAnswer(city)})
        return f"Your main audience is saved: {city.standard if city else 'not sure'}"

    async def confirm(self) -> str:
        async with self._open_context() as ctx:
            await brands.confirm_brand(ctx, self.brand_id, creator_id=self._creator_id)
        return f"The brand is confirmed, and HQ can find it. Its ID is {self.brand_id}"

    async def retry_image(self, number: str) -> str:
        async with self._open_context() as ctx:
            images = dict(enumerate(await images_of_brand(ctx, self.brand_id), start=1))
            image = images.get(int(number)) if number.isdecimal() else None
            if image is None:
                return "There is no image with this number. Write /images to see the list"
            job = image.job
            await retry_image(ctx, self.brand_id, job.id, creator_id=self._creator_id)
        self._announced.pop(job.id, None)
        self._app.state.worker.wake()
        return "It is being made again"

    async def images(self, *, only_new: bool = False) -> list[str]:
        """How each image is. The finished ones are also copied to a folder, to open them."""
        async with self._open_context() as ctx:
            brand = await brands.get_brand(ctx, self.brand_id, creator_id=self._creator_id)
            images = await images_of_brand(ctx, self.brand_id)
            dishes = {dish.id: dish.name.value for dish in brand.dishes}
            lines = []
            for number, image in enumerate(images, start=1):
                job, progress = image.job, image.job.progress
                is_new = self._announced.get(job.id) is not progress
                if only_new and (not is_new or progress is ImageProgress.PENDING):
                    continue
                self._announced[job.id] = progress
                name = job.kind.value
                if image.logo_number is not None:
                    name += f" {image.logo_number}"
                if job.dish_id is not None:
                    name += f" {dishes.get(job.dish_id, '(removed)')}"
                line = f"  {number}. {name}: {progress.value}"
                if job.file_id is not None:
                    line += f", {await self._copy(ctx, number, image, job.file_id)}"
                    if job.file_id == brand.logo_file_id:
                        line += " (chosen as the logo)"
                if job.error is not None:
                    line += f" ({job.error}). To make it again: /retry {number}"
                lines.append(line)
            if brand.logo_file_id in self._attached_ids and not only_new:
                own = self._attached_ids.index(brand.logo_file_id) + 1
                lines.append(f"  Your file {own} is the logo")
        return lines

    async def _copy(self, ctx: Context, number: int, image: BrandImage, file_id: UUID) -> Path:
        file = await files.get_file(ctx, file_id, creator_id=self._creator_id)
        folder = self._settings.data_dir / "evals" / f"images_{self.brand_id}"
        path = folder / f"{number:02d}_{image.job.kind.value}.{file.type.value}"
        content = await self._app.state.storage.read(file.location)

        def write() -> None:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

        await asyncio.to_thread(write)
        return path

    async def pending_images(self) -> int:
        async with self._open_context() as ctx:
            images = await images_of_brand(ctx, self.brand_id)
        return sum(image.job.progress is ImageProgress.PENDING for image in images)

    async def wait_for_images(self) -> None:
        """Otherwise an image that is already being paid for would be lost."""
        while await self.pending_images():  # noqa: ASYNC110 - the worker has no event for this
            await asyncio.sleep(0.5)

    async def unfinished_of_others(self) -> int:
        """The worker makes everything that is waiting in the database, whoever asked for it."""
        async with self._open_context() as ctx:
            repository = ImageJobRepository(ctx.session)
            return len(
                await repository.with_status(ImageStatus.PENDING)
                + await repository.with_status(ImageStatus.RUNNING)
            )

    async def retry(self) -> None:
        await self._show(
            await self._turns.retry(self._conversation_id, creator_id=self._creator_id)
        )

    async def _show(self, events: AsyncIterator[TurnEvent]) -> None:
        print("\nAgent: ", end="", flush=True)
        async for event in events:
            if isinstance(event, ai.TextPiece):
                print(event.text, end="", flush=True)
            elif isinstance(event, TurnFailed):
                print(f"[{event.message}]" + (" Write /retry." if event.can_retry else ""), end="")
        print(f"\n\n[{dollars(await self.cost())} so far]")

    async def cost(self) -> int:
        async with self._open_context() as ctx:
            return await ai.get_ai_cost_micro_usd(ctx, self._conversation_id)

    async def saved(self) -> list[str]:
        async with self._open_context() as ctx:
            known = await brands.get_brand_for_ai(ctx, self.brand_id, creator_id=self._creator_id)
            brand = await brands.get_brand(ctx, self.brand_id, creator_id=self._creator_id)
            lines = [*saved_lines(known), f"    status: {brand.status.value}", *recipe_lines(brand)]
        images = await self.images()
        return [*lines, *(["  Images:", *images] if images else [])]

    async def transcript(self) -> str | None:
        """Everything said and saved, or nothing if nobody wrote."""
        async with self._open_context() as ctx:
            messages = await ai.get_visible_messages(ctx, self._conversation_id)
        if not messages:
            return None
        instructions = self._settings.agent_instructions
        models = f"{self._app.state.llm.model} and {self._app.state.images.model}"
        title = f"Model: {models}. Instructions: {instructions}."
        cost = f"Cost: {dollars(await self.cost())}. Brand: {self.brand_id}"
        lines = [
            title,
            cost,
            "",
            *self._attached,
            *message_lines(messages),
            "",
            *await self.saved(),
        ]
        return "\n".join(lines) + "\n"

    async def close(self) -> None:
        await close_app(self._app)


def is_application_running() -> bool:
    with contextlib.suppress(OSError), socket.create_connection((HOST, PORT), timeout=1):
        return True
    return False


def main(arguments: Sequence[str] | None = None, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m evals.chat", description="Talks with the agent, to create one brand."
    )
    parser.add_argument(
        "--free", action="store_true", help="fixed test replies and test images, without any cost"
    )
    parser.add_argument(
        "--free-images", action="store_true", help="the real Claude, but free test images"
    )
    parser.add_argument(
        "--instructions",
        choices=versions(),
        default=CURRENT_VERSION,
        help="version of the agent instructions, to compare them (default: the current one)",
    )
    given = parser.parse_args(arguments)
    free = given.free
    settings = settings or get_settings()
    if not free and not settings.anthropic_api_key:
        print("Put your ANTHROPIC_API_KEY in backend/.env, or use --free", file=sys.stderr)
        return 2
    free_images = free or given.free_images
    if not free_images and not settings.gemini_api_key:
        print("Put your GEMINI_API_KEY in backend/.env, or use --free-images", file=sys.stderr)
        return 2
    if not settings.worker_in_api:
        # `melio-worker` would make some of the images, perhaps with the paid generator.
        print(
            "Stop `uv run melio-worker` and set MELIO_WORKER_IN_API=true first: both would make "
            "images",
            file=sys.stderr,
        )
        return 2
    if is_application_running():
        # Its worker would make some of the images, perhaps with the free generator.
        print(
            "Stop the application (`uv run melio`) first: both would make images", file=sys.stderr
        )
        return 2
    settings = settings.model_copy(
        update={
            "llm_provider": "fake" if free else "anthropic",
            "image_provider": "fake" if free_images else "gemini",
            "agent_instructions": given.instructions,
        }
    )

    creator_id = create_sample_creator(settings)  # it also updates the database
    with BackgroundLoop() as runner:
        chat = Chat(settings, creator_id)
        # Only the conversation on the screen. Failures are shown by the chat itself.
        structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.CRITICAL))
        try:
            others = runner.run(chat.unfinished_of_others())
            if others and not free_images:
                print(
                    f"Your local database has {others} unfinished images of other brands, and "
                    "they would be paid for too. To finish them for free, set "
                    "MELIO_IMAGE_PROVIDER=fake in backend/.env, start `uv run melio` for a "
                    "minute and stop it",
                    file=sys.stderr,
                )
                return 2
            runner.run(chat.start())
            replies = "free test replies" if free else f"{settings.llm_model}, which costs money"
            pictures = "free test images" if free_images else f"images of {settings.image_model}"
            print(f"\nNew brand ({replies}; {pictures}). Write your idea.\n\n{HELP}")
            with contextlib.suppress(EOFError, KeyboardInterrupt):  # Ctrl+D and Ctrl+C
                _talk(runner, chat)
            with contextlib.suppress(KeyboardInterrupt):
                if pending := runner.run(chat.pending_images()):
                    print(f"\nWaiting for {pending} images that are being made...")
                    runner.run(chat.wait_for_images())
            if text := runner.run(chat.transcript()):
                folder = settings.data_dir / "evals"
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"chat_{chat.brand_id}.txt"
                path.write_text(text, encoding="utf-8")
                print(f"\nConversation saved in {path}")
        finally:
            runner.run(chat.close())
    return 0


def _talk(runner: BackgroundLoop, chat: Chat) -> None:
    while True:
        if news := runner.run(chat.images(only_new=True)):
            print("\n".join(["\nImages:", *news]))
        text = input("\nYou: ").strip()
        try:
            match text:
                case "":
                    continue
                case "/exit":
                    return
                case "/brand":
                    print("\n".join(runner.run(chat.saved())))
                case "/accept":
                    print(f"[{runner.run(chat.accept())}]")
                case "/confirm":
                    print(f"[{runner.run(chat.confirm())}]")
                case "/images":
                    print("\n".join(runner.run(chat.images()) or ["No images yet"]))
                    print(f"[{dollars(runner.run(chat.cost()))} so far]")
                case "/retry":
                    runner.run(chat.retry())
                case _ if text.startswith("/retry "):
                    print(f"[{runner.run(chat.retry_image(text.removeprefix('/retry ').strip()))}]")
                case _ if text.startswith("/logo"):
                    print(f"[{runner.run(chat.choose_logo(text.removeprefix('/logo')))}]")
                case _ if text.startswith("/followers"):
                    given = text.removeprefix("/followers").strip()
                    print(f"[{runner.run(chat.answer_followers(given))}]")
                case _ if text.startswith("/audience"):
                    given = text.removeprefix("/audience").strip()
                    print(f"[{runner.run(chat.answer_audience(given))}]")
                case _ if text.startswith("/file "):
                    # Dragging a file to the terminal can add quotes around its path.
                    path = Path(text.removeprefix("/file ").strip(" '\"")).expanduser()
                    print(f"[{runner.run(chat.attach(path))}]")
                case _ if text.startswith("/"):
                    print(HELP)
                case _:
                    runner.run(chat.say(text))
        except DomainError as error:  # such as a retry when nothing failed
            missing = ", ".join(item["label"] for item in error.details.get("missing", []))
            print(f"[{error}" + (f". Missing: {missing}]" if missing else "]"))


if __name__ == "__main__":
    sys.exit(main())
