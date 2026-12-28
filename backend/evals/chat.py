"""A conversation with the agent in the terminal: `uv run python -m evals.chat`.

For trying the agent by hand (task 3.16). It works like the application, with the local
database, so HQ can open the brand afterwards. The creator is an internal tester.
"""

import argparse
import asyncio
import contextlib
import logging
import readline  # noqa: F401 - lets `input` edit the line and recall earlier ones
import sys
from collections.abc import AsyncIterator, Sequence
from pathlib import Path
from uuid import UUID

import structlog

from evals.report import dollars, message_lines, recipe_lines, saved_lines
from melio.dev import create_sample_creator
from melio.infra.context import context_opener
from melio.infra.settings import Settings, get_settings
from melio.kernel.errors import DomainError
from melio.main import create_app
from melio.modules import ai, brands
from melio.modules.ai.agent import TurnEvent, TurnFailed
from melio.modules.ai.application.conversations import start_conversation
from melio.modules.ai.application.uploads import attach_file
from melio.modules.ai.prompts import CURRENT_VERSION, versions
from melio.modules.ai.turns import TurnRunner
from melio.modules.partners.application.profile import accept_privacy_notice

HELP = (
    "/file and its path: attach a file that you have the rights to. "
    "/brand: what has been saved. /retry: after a failure. /exit: finish."
)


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

    async def start(self) -> None:
        async with self._open_context() as ctx:
            version = self._settings.privacy_notice_version
            await accept_privacy_notice(ctx, self._creator_id, version=version)
            started = (await start_conversation(ctx, self._creator_id)).conversation
        self._conversation_id, self.brand_id = started.id, started.brand_id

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
        result = f"cannot be read ({file.problem.value})" if file.problem else "attached"
        self._attached.append(f"  File {len(self._attached) + 1}: {file.name}, {result}")
        return f"{file.name}: {result}. The agent sees it with your next message."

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
            return [*saved_lines(known), *recipe_lines(brand)]

    async def transcript(self) -> str | None:
        """Everything said and saved, or nothing if nobody wrote."""
        async with self._open_context() as ctx:
            messages = await ai.get_visible_messages(ctx, self._conversation_id)
        if not messages:
            return None
        instructions = self._settings.agent_instructions
        title = f"Model: {self._app.state.llm.model}. Instructions: {instructions}."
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
        await self._turns.close()
        await self._app.state.llm.close()
        await self._app.state.database.dispose()


def main(arguments: Sequence[str] | None = None, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m evals.chat", description="Talks with the agent, to create one brand."
    )
    parser.add_argument(
        "--free", action="store_true", help="a fixed test reply instead of the real Claude"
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
    settings = settings.model_copy(
        update={
            "llm_provider": "fake" if free else "anthropic",
            "agent_instructions": given.instructions,
        }
    )

    creator_id = create_sample_creator(settings)  # it also updates the database
    # One event loop for everything, and `input` outside it, so that Ctrl+C works.
    with asyncio.Runner() as runner:
        chat = Chat(settings, creator_id)
        # Only the conversation on the screen. Failures are shown by the chat itself.
        structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.CRITICAL))
        try:
            runner.run(chat.start())
            cost = "free test replies" if free else f"{settings.llm_model}, this costs money"
            print(f"\nNew brand ({cost}). Write your idea.\n{HELP}")
            with contextlib.suppress(EOFError, KeyboardInterrupt):  # Ctrl+D and Ctrl+C
                _talk(runner, chat)
            if text := runner.run(chat.transcript()):
                folder = settings.data_dir / "evals"
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"chat_{chat.brand_id}.txt"
                path.write_text(text, encoding="utf-8")
                print(f"\nConversation saved in {path}")
        finally:
            runner.run(chat.close())
    return 0


def _talk(runner: asyncio.Runner, chat: Chat) -> None:
    while True:
        text = input("\nYou: ").strip()
        try:
            match text:
                case "":
                    continue
                case "/exit":
                    return
                case "/brand":
                    print("\n".join(runner.run(chat.saved())))
                case "/retry":
                    runner.run(chat.retry())
                case _ if text.startswith("/file "):
                    # Dragging a file to the terminal can add quotes around its path.
                    path = Path(text.removeprefix("/file ").strip(" '\"")).expanduser()
                    print(f"[{runner.run(chat.attach(path))}]")
                case _ if text.startswith("/"):
                    print(HELP)
                case _:
                    runner.run(chat.say(text))
        except DomainError as error:  # such as a retry when nothing failed
            print(f"[{error}]")


if __name__ == "__main__":
    sys.exit(main())
