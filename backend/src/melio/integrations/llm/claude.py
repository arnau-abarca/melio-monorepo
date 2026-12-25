"""The Claude adapter (task 2.7). The only place that uses the Anthropic SDK."""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator, Sequence
from contextlib import AsyncExitStack
from dataclasses import replace
from typing import Any, Literal, cast

import anthropic
import structlog
from anthropic.types import Message, MessageParam, TextBlockParam, ToolParam

from melio.modules.ai import (
    ActionCall,
    ActionDefinition,
    ActionResults,
    AgentReply,
    CreatorMessage,
    HistoryItem,
    LlmError,
    StopReason,
    SystemNote,
    TextPiece,
    TokenUsage,
    TurnRequest,
    TurnResult,
)

logger = structlog.get_logger("melio.llm")

# The model's private thinking counts towards this limit too, so it is well above the
# length of a reply.
MAX_TOKENS = 16_000
RETRIES = 2  # by the SDK, with pauses, and only before the reply starts
SILENCE_LIMIT = 60.0  # seconds without receiving anything
TIME_LIMIT = 180.0  # seconds for one call, retries included

_STOP_REASONS = {
    "end_turn": StopReason.DONE,
    "tool_use": StopReason.ACTIONS,
    "max_tokens": StopReason.TOO_LONG,
    "model_context_window_exceeded": StopReason.TOO_LONG,
    "refusal": StopReason.REFUSED,
}


class AnthropicLlmProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        effort: Literal["low", "medium", "high"] = "medium",
        time_limit: float = TIME_LIMIT,
        http_client: anthropic.DefaultAsyncHttpxClient | None = None,
    ) -> None:
        self._model = model
        self._effort: Literal["low", "medium", "high"] = effort
        self._time_limit = time_limit
        self._client = anthropic.AsyncAnthropic(
            api_key=api_key,
            max_retries=RETRIES,
            timeout=anthropic.Timeout(SILENCE_LIMIT, connect=10.0),
            http_client=http_client,
        )

    @property
    def model(self) -> str:
        return self._model

    async def close(self) -> None:
        await self._client.close()

    async def stream_turn(self, request: TurnRequest) -> AsyncIterator[TextPiece | TurnResult]:
        origin = _origin(self._model, request)
        deadline = asyncio.get_running_loop().time() + self._time_limit
        try:
            async with AsyncExitStack() as stack:
                # The time limit covers waiting for Claude, not what the caller does between
                # pieces, so it is applied to each wait separately.
                async with asyncio.timeout_at(deadline):
                    stream = await stack.enter_async_context(
                        self._client.messages.stream(
                            model=self._model,
                            max_tokens=MAX_TOKENS,
                            output_config={"effort": self._effort},
                            system=_instructions(request.instructions),
                            tools=[_tool(action) for action in request.actions],
                            messages=_messages(request.history, origin),
                            # Saves the history so far, so that the next call can reuse it.
                            cache_control={"type": "ephemeral"},
                        )
                    )
                events = aiter(stream)
                while True:
                    async with asyncio.timeout_at(deadline):
                        event = await anext(events, None)
                    if event is None:
                        break
                    if event.type == "text":
                        yield TextPiece(event.text)
                async with asyncio.timeout_at(deadline):
                    message = await stream.get_final_message()
        except (anthropic.AnthropicError, TimeoutError, ValueError) as error:
            raise _llm_error(error) from None
        yield _result(message, self._model, origin)


def _instructions(text: str) -> list[TextBlockParam]:
    # Saved separately, because every conversation shares the same instructions.
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def _tool(action: ActionDefinition) -> ToolParam:
    return {
        "name": action.name,
        "description": action.description,
        "input_schema": dict(action.input_schema),
    }


def _origin(model: str, request: TurnRequest) -> str:
    """Changes whenever the model, the instructions or the actions do."""
    actions = [[a.name, a.description, a.input_schema] for a in request.actions]
    produced_by = json.dumps([model, request.instructions, actions], sort_keys=True)
    return hashlib.sha256(produced_by.encode()).hexdigest()[:16]


def _messages(history: Sequence[HistoryItem], origin: str) -> list[MessageParam]:
    """The conversation, in a form that Claude still accepts after we change something.

    Claude ties its private thinking to the model, instructions and actions that produced it,
    and can reject the request if they are different now. So, up to the last reply made with
    others, the thinking is left out. What was said, and the actions, always stay.
    """
    changed_at = max(
        (i for i, item in enumerate(history) if _is_from_another(item, origin)), default=-1
    )
    return [
        _message(_without_thinking(item) if i <= changed_at else item)
        for i, item in enumerate(history)
    ]


def _is_from_another(item: HistoryItem, origin: str) -> bool:
    return isinstance(item, AgentReply) and item.origin != origin


def _without_thinking(item: HistoryItem) -> HistoryItem:
    if not isinstance(item, AgentReply):
        return item
    hidden = ("thinking", "redacted_thinking")
    return replace(item, content=tuple(b for b in item.content if b["type"] not in hidden))


def _message(item: HistoryItem) -> MessageParam:
    match item:
        case CreatorMessage(text):
            return {"role": "user", "content": text}
        case SystemNote(text):
            return {"role": "system", "content": text}
        case AgentReply(content):
            # Sent back exactly as it came, including the parts only Claude can read.
            return cast(MessageParam, {"role": "assistant", "content": list(content)})
        case ActionResults(results):
            return {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": result.call_id,
                        "content": result.content,
                        "is_error": result.is_error,
                    }
                    for result in results
                ],
            }


def _result(message: Message, model: str, origin: str) -> TurnResult:
    stop_reason = _STOP_REASONS.get(message.stop_reason or "", StopReason.OTHER)
    calls = tuple(
        ActionCall(id=block.id, name=block.name, input=cast(dict[str, Any], block.input))
        for block in message.content
        if block.type == "tool_use"
    )
    usage = message.usage
    return TurnResult(
        reply=AgentReply(
            tuple(block.to_dict(mode="json") for block in message.content),
            text="".join(block.text for block in message.content if block.type == "text"),
            origin=origin,
        ),
        action_calls=calls if stop_reason is StopReason.ACTIONS else (),
        usage=TokenUsage(
            input_tokens=usage.input_tokens,
            cache_write_tokens=usage.cache_creation_input_tokens or 0,
            cache_read_tokens=usage.cache_read_input_tokens or 0,
            output_tokens=usage.output_tokens,
        ),
        stop_reason=stop_reason,
        model=model,
    )


def _llm_error(error: Exception) -> LlmError:
    # Only the kind of error: the provider's text could repeat what the creator wrote.
    status = error.status_code if isinstance(error, anthropic.APIStatusError) else None
    request_id = error.request_id if isinstance(error, anthropic.APIStatusError) else None
    logger.warning(
        "llm_failed", error=type(error).__name__, status=status, provider_request_id=request_id
    )
    if status is not None and 400 <= status < 500 and status not in (408, 409, 429):
        # Such as a wrong key, no credit left or an invalid request: trying again won't help.
        return LlmError("The AI assistant is not set up correctly", code="ai_misconfigured")
    return LlmError("The AI assistant is not available right now. Please try again")
