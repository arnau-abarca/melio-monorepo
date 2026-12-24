"""A free stand-in for the conversation model, with prepared replies (task 2.6)."""

import asyncio
import re
from collections.abc import AsyncIterator, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from melio.modules.ai import (
    ActionCall,
    AgentReply,
    LlmError,
    StopReason,
    TextPiece,
    TokenUsage,
    TurnRequest,
    TurnResult,
)

FAKE_MODEL = "fake"


@dataclass(frozen=True, slots=True, kw_only=True)
class PreparedReply:
    text: str = ""
    # Action name and input, in order
    actions: tuple[tuple[str, Mapping[str, Any]], ...] = ()
    usage: TokenUsage = field(default_factory=lambda: TokenUsage(input_tokens=10, output_tokens=5))
    # Worked out from the actions unless given
    stop_reason: StopReason | None = None


class FakeLlmProvider:
    """Plays the replies in order, one per call. An `LlmError` in the list is raised.

    `requests` keeps everything it was asked, so tests can check what would reach the
    provider. Once the replies run out it uses `default`, or fails if there is none.
    """

    def __init__(
        self,
        replies: Iterable[PreparedReply | LlmError] = (),
        default: PreparedReply | None = None,
        *,
        pause: float = 0,  # seconds before each piece, to look like a real reply
    ) -> None:
        self._replies = list(replies)
        self._default = default
        self._pause = pause
        self.requests: list[TurnRequest] = []

    @property
    def model(self) -> str:
        return FAKE_MODEL

    def prepare(self, *replies: PreparedReply | LlmError) -> None:
        """Adds replies to play next."""
        self._replies += replies

    async def close(self) -> None:
        pass

    async def stream_turn(self, request: TurnRequest) -> AsyncIterator[TextPiece | TurnResult]:
        self.requests.append(request)
        reply = self._replies.pop(0) if self._replies else self._default
        if reply is None:
            raise AssertionError("FakeLlmProvider has no prepared replies left")
        if isinstance(reply, LlmError):
            raise reply

        for piece in re.findall(r"\s*\S+\s*$|\s*\S+", reply.text):
            if self._pause:
                await asyncio.sleep(self._pause)
            yield TextPiece(piece)
        calls = tuple(
            ActionCall(id=f"fake-{len(self.requests)}-{number}", name=name, input=action_input)
            for number, (name, action_input) in enumerate(reply.actions, start=1)
        )
        stop_reason = reply.stop_reason or (StopReason.ACTIONS if calls else StopReason.DONE)
        content: list[Mapping[str, Any]] = []
        if reply.text:
            content.append({"type": "text", "text": reply.text})
        content += [
            {"type": "tool_use", "id": call.id, "name": call.name, "input": dict(call.input)}
            for call in calls
        ]
        yield TurnResult(
            reply=AgentReply(tuple(content), text=reply.text),
            action_calls=calls if stop_reason is StopReason.ACTIONS else (),
            usage=reply.usage,
            stop_reason=stop_reason,
            model=FAKE_MODEL,
        )
