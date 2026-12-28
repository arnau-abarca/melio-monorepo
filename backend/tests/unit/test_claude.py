"""The Claude adapter, with sample responses and no network (task 2.7)."""

import asyncio
import json
from base64 import b64decode
from collections.abc import AsyncIterator, Callable
from dataclasses import replace
from typing import Any
from uuid import uuid7

import anthropic
import httpx2
import pytest
from structlog.testing import capture_logs

from melio.integrations.llm.claude import AnthropicLlmProvider
from melio.modules.ai import (
    ActionDefinition,
    ActionResult,
    ActionResults,
    AgentReply,
    AttachedFile,
    CreatorMessage,
    ImageContent,
    LlmError,
    LlmFileError,
    PdfContent,
    StopReason,
    SystemNote,
    TextContent,
    TextPiece,
    TokenUsage,
    TurnRequest,
    TurnResult,
)

type Handler = Callable[[httpx2.Request], httpx2.Response]

THINKING = {"type": "thinking", "thinking": "", "signature": "sig-1"}
SAVE = ActionDefinition(
    name="save_restaurant_concept",
    description="Saves the concept",
    input_schema={"type": "object", "properties": {"main_cuisine": {"type": "string"}}},
)
REQUEST = TurnRequest(
    instructions="Be kind.", history=(CreatorMessage("a Greek place"),), actions=(SAVE,)
)


def event(kind: str, **data: Any) -> str:
    return f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n"


def sample(*, stop_reason: str, with_action: bool = False) -> str:
    """A streamed reply: private thinking, text in two pieces and, if asked, an action."""
    usage = {
        "input_tokens": 12,
        "cache_creation_input_tokens": 300,
        "cache_read_input_tokens": 2000,
        "output_tokens": 1,
    }
    message = {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
        "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage,
    }  # fmt: skip
    events = [
        event("message_start", message=message),
        event("content_block_start", index=0, content_block={**THINKING, "signature": ""}),
        event(
            "content_block_delta", index=0, delta={"type": "signature_delta", "signature": "sig-1"}
        ),
        event("content_block_stop", index=0),
        event("content_block_start", index=1, content_block={"type": "text", "text": ""}),
        event("content_block_delta", index=1, delta={"type": "text_delta", "text": "Greek "}),
        event("content_block_delta", index=1, delta={"type": "text_delta", "text": "tacos!"}),
        event("content_block_stop", index=1),
    ]
    if with_action:
        block = {"type": "tool_use", "id": "toolu_1", "name": SAVE.name, "input": {}}
        events += [
            event("content_block_start", index=2, content_block=block),
            *(
                event(
                    "content_block_delta",
                    index=2,
                    delta={"type": "input_json_delta", "partial_json": part},
                )
                for part in ('{"main_cui', 'sine": "Greek"}')
            ),
            event("content_block_stop", index=2),
        ]
    events += [
        event(
            "message_delta",
            delta={"stop_reason": stop_reason, "stop_sequence": None},
            usage={"output_tokens": 45},
        ),
        event("message_stop"),
    ]
    return "".join(events)


def reply(text: str) -> httpx2.Response:
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, text=text)


def failure(status: int, kind: str) -> httpx2.Response:
    body = {"type": "error", "error": {"type": kind, "message": "about: a Greek place"}}
    return httpx2.Response(status, headers={"retry-after-ms": "1"}, json=body)


def provider(
    handler: Handler, time_limit: float = 5.0, model: str = "claude-opus-5-5"
) -> AnthropicLlmProvider:
    return AnthropicLlmProvider(
        api_key="test-key",
        model=model,
        time_limit=time_limit,
        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler)),
    )


async def play(
    handler: Handler,
    request: TurnRequest = REQUEST,
    time_limit: float = 5.0,
    model: str = "claude-opus-5-5",
) -> tuple[list[str], TurnResult]:
    claude = provider(handler, time_limit, model)
    try:
        items = [item async for item in claude.stream_turn(request)]
    finally:
        await claude.close()
    *pieces, result = items
    assert isinstance(result, TurnResult)
    return [piece.text for piece in pieces if isinstance(piece, TextPiece)], result


async def test_a_text_reply() -> None:
    pieces, result = await play(lambda _: reply(sample(stop_reason="end_turn")))
    assert pieces == ["Greek ", "tacos!"]
    assert result.stop_reason is StopReason.DONE
    assert result.action_calls == ()
    assert result.model == "claude-opus-5-5"
    assert result.usage == TokenUsage(
        input_tokens=12, cache_write_tokens=300, cache_read_tokens=2000, output_tokens=45
    )
    # Kept exactly as received, private thinking included.
    assert result.reply.content == (THINKING, {"type": "text", "text": "Greek tacos!"})


async def test_an_action_call() -> None:
    _, result = await play(lambda _: reply(sample(stop_reason="tool_use", with_action=True)))
    assert result.stop_reason is StopReason.ACTIONS
    [call] = result.action_calls
    assert (call.id, call.name, call.input) == ("toolu_1", SAVE.name, {"main_cuisine": "Greek"})
    assert result.reply.content[-1] == {
        "type": "tool_use", "id": "toolu_1", "name": SAVE.name, "input": {"main_cuisine": "Greek"},
    }  # fmt: skip


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("max_tokens", StopReason.TOO_LONG),
        ("model_context_window_exceeded", StopReason.TOO_LONG),
        ("refusal", StopReason.REFUSED),
        ("something_new", StopReason.OTHER),
    ],
)
async def test_an_incomplete_reply_runs_no_actions(reason: str, expected: StopReason) -> None:
    _, result = await play(lambda _: reply(sample(stop_reason=reason, with_action=True)))
    assert result.stop_reason is expected
    assert result.action_calls == ()


async def test_what_is_sent_to_claude() -> None:
    sent: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return reply(sample(stop_reason="end_turn"))

    _, result = await play(handler)  # to learn how replies made this way are marked
    earlier = (THINKING, {"type": "tool_use", "id": "toolu_1", "name": SAVE.name, "input": {}})
    history = (
        CreatorMessage("a Greek place"),
        SystemNote("The brand is empty."),
        AgentReply(earlier, origin=result.reply.origin),
        ActionResults((ActionResult("toolu_1", "main_cuisine is missing", is_error=True),)),
    )
    await play(handler, TurnRequest(instructions="Be kind.", history=history, actions=(SAVE,)))
    body = sent[-1]
    assert body["model"] == "claude-opus-5-5"
    assert body["stream"] is True
    assert body["output_config"] == {"effort": "medium"}
    assert body["cache_control"] == {"type": "ephemeral"}
    assert body["system"] == [
        {"type": "text", "text": "Be kind.", "cache_control": {"type": "ephemeral"}}
    ]
    assert [tool["name"] for tool in body["tools"]] == [SAVE.name]
    assert body["messages"] == [
        {"role": "user", "content": "a Greek place"},
        {"role": "system", "content": "The brand is empty."},
        {"role": "assistant", "content": list(earlier)},
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": "toolu_1",
                    "content": "main_cuisine is missing",
                    "is_error": True,
                }
            ],
        },
    ]
    # Opus 5.5 rejects these.
    assert not {"temperature", "top_p", "top_k", "tool_choice", "thinking"} & set(body)


async def test_attached_files_are_sent_before_the_words() -> None:
    sent: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return reply(sample(stop_reason="end_turn"))

    photo, recipe, notes, broken = (uuid7() for _ in range(4))
    files = {
        photo: AttachedFile(label="File 1.", content=ImageContent(b"\xff\xfeimage")),
        recipe: AttachedFile(label="File 2.", content=PdfContent(b"%PDF-1.4" * 20)),
        notes: AttachedFile(label="File 3.", content=TextContent("1 l de leche")),
        broken: AttachedFile(label="File 4. It cannot be read.", content=None),
    }
    history = (CreatorMessage("my recipe", (photo, recipe, notes, broken)),)
    await play(handler, TurnRequest(instructions="Be kind.", history=history, files=files))

    [message] = sent[0]["messages"]
    label, image, label_2, pdf, label_3, text, label_4, words = message["content"]
    assert [b["text"] for b in (label, label_2, label_3, label_4, words)] == [
        "File 1.", "File 2.", "File 3.", "File 4. It cannot be read.", "my recipe",
    ]  # fmt: skip
    assert (image["type"], image["source"]["type"]) == ("image", "base64")
    assert image["source"]["media_type"] == "image/webp"
    assert b64decode(image["source"]["data"], validate=True) == b"\xff\xfeimage"
    assert (pdf["type"], pdf["source"]["media_type"]) == ("document", "application/pdf")
    assert b64decode(pdf["source"]["data"], validate=True) == b"%PDF-1.4" * 20  # no line breaks
    assert text == {
        "type": "document",
        "source": {"type": "text", "media_type": "text/plain", "data": "1 l de leche"},
    }
    assert "File 1" not in json.dumps(sent[0]["system"])


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("messages.0.content.1.pdf.source.base64.data: The PDF specified was not valid.", True),
        ("Could not process image", True),
        ("Your credit balance is too low", False),
    ],
)
async def test_a_file_that_claude_cannot_open(message: str, expected: bool) -> None:
    body = {"type": "error", "error": {"type": "invalid_request_error", "message": message}}
    with pytest.raises(LlmError) as caught:
        await play(lambda _: httpx2.Response(400, json=body))
    assert isinstance(caught.value, LlmFileError) is expected


NEW_ACTION = replace(SAVE, description="Saves the concept and the language")


@pytest.mark.parametrize(
    ("changes", "model", "kept"),
    [
        ({}, "claude-opus-5-5", True),
        ({"instructions": "Be kind and brief."}, "claude-opus-5-5", False),
        ({"actions": (NEW_ACTION,)}, "claude-opus-5-5", False),
        ({"actions": ()}, "claude-opus-5-5", False),
        ({}, "claude-opus-5-6", False),
    ],
)
async def test_old_thinking_is_only_sent_if_nothing_changed(
    changes: dict[str, Any], model: str, kept: bool
) -> None:
    """Claude can reject its own thinking under other instructions, actions or model."""
    sent: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return reply(sample(stop_reason="end_turn"))

    _, first = await play(handler)
    history = (*REQUEST.history, first.reply, CreatorMessage("And now?"))
    later = replace(REQUEST, history=history, **changes)
    _, second = await play(handler, later, model=model)
    types = [block["type"] for block in sent[1]["messages"][1]["content"]]
    assert types == (["thinking", "text"] if kept else ["text"])

    # The new reply keeps its thinking from then on; the old one still goes without it.
    await play(
        handler,
        replace(later, history=(*history, second.reply, CreatorMessage("More"))),
        model=model,
    )
    messages = sent[2]["messages"]
    assert messages[: len(history)] == sent[1]["messages"]
    assert [block["type"] for block in messages[3]["content"]] == ["thinking", "text"]


async def test_thinking_is_never_missing_from_the_middle() -> None:
    """If the instructions change and change back, only the oldest thinking may go."""
    sent: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return reply(sample(stop_reason="end_turn"))

    history: tuple[Any, ...] = ()
    for instructions in ("one", "two", "one", "one"):
        history = (*history, CreatorMessage("Hi"))
        _, result = await play(handler, TurnRequest(instructions=instructions, history=history))
        history = (*history, result.reply)
    has_thinking = [
        any(block["type"] == "thinking" for block in message["content"])
        for message in sent[-1]["messages"]
        if message["role"] == "assistant"
    ]
    assert has_thinking == [False, False, True]


async def test_a_busy_provider_is_tried_again() -> None:
    answers = [failure(529, "overloaded_error"), reply(sample(stop_reason="end_turn"))]
    pieces, _ = await play(lambda _: answers.pop(0))
    assert pieces == ["Greek ", "tacos!"]
    assert answers == []


@pytest.mark.parametrize(
    ("status", "kind", "code", "calls"),
    [
        (529, "overloaded_error", "ai_unavailable", 3),
        (429, "rate_limit_error", "ai_unavailable", 3),
        (401, "authentication_error", "ai_misconfigured", 1),
        (400, "invalid_request_error", "ai_misconfigured", 1),
    ],
)
async def test_failures_hide_the_details(status: int, kind: str, code: str, calls: int) -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return failure(status, kind)

    with capture_logs() as logs, pytest.raises(LlmError) as error:
        await play(handler)
    assert error.value.code == code
    assert len(requests) == calls
    assert "Greek" not in str(error.value)
    [line] = [entry for entry in logs if entry["event"] == "llm_failed"]
    assert line["status"] == status
    assert "Greek" not in str(line)
    assert "test-key" not in str(line)


async def test_a_failure_halfway_through_the_reply() -> None:
    start = sample(stop_reason="end_turn").split("event: content_block_stop")[0]
    broken = start + event("error", error={"type": "overloaded_error", "message": "busy"})
    with pytest.raises(LlmError) as error:
        await play(lambda _: reply(broken))
    assert error.value.code == "ai_unavailable"


async def test_a_reply_that_never_ends_is_stopped() -> None:
    class Endless(httpx2.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield sample(stop_reason="end_turn").split("event: message_delta")[0].encode()
            while True:
                await asyncio.sleep(0.01)
                yield event("ping").encode()

    def handler(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=Endless())

    with pytest.raises(LlmError) as error:
        await play(handler, time_limit=0.2)
    assert error.value.code == "ai_unavailable"
