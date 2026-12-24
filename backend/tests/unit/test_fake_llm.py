"""The free test version of the conversation model (task 2.6)."""

import pytest

from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.modules.ai import (
    CreatorMessage,
    LlmError,
    LlmProvider,
    StopReason,
    TextPiece,
    TurnRequest,
    TurnResult,
)

REQUEST = TurnRequest(instructions="Be kind.", history=(CreatorMessage("a Greek place"),))


async def play(provider: LlmProvider) -> tuple[list[str], TurnResult]:
    items = [item async for item in provider.stream_turn(REQUEST)]
    *pieces, result = items
    assert isinstance(result, TurnResult)
    return [piece.text for piece in pieces if isinstance(piece, TextPiece)], result


async def test_plays_a_prepared_reply_and_records_the_request() -> None:
    fake = FakeLlmProvider([PreparedReply(text="Hola! Què tal?\nBé.")])
    pieces, result = await play(fake)
    assert len(pieces) == 4
    assert "".join(pieces) == "Hola! Què tal?\nBé."
    assert result.stop_reason is StopReason.DONE
    assert result.reply.content == ({"type": "text", "text": "Hola! Què tal?\nBé."},)
    assert fake.requests == [REQUEST]


async def test_plays_action_calls_and_then_the_next_reply() -> None:
    concept = {"main_cuisine": "Greek"}
    fake = FakeLlmProvider(
        [PreparedReply(actions=(("save_restaurant_concept", concept),)), PreparedReply(text="Done")]
    )
    _, result = await play(fake)
    assert result.stop_reason is StopReason.ACTIONS
    [call] = result.action_calls
    assert (call.name, call.input) == ("save_restaurant_concept", concept)
    assert result.reply.content[0]["id"] == call.id
    _, result = await play(fake)
    assert result.action_calls == ()
    assert len(fake.requests) == 2


async def test_a_cut_off_reply_runs_no_actions() -> None:
    fake = FakeLlmProvider([PreparedReply(actions=(("x", {}),), stop_reason=StopReason.TOO_LONG)])
    _, result = await play(fake)
    assert result.action_calls == ()


async def test_can_fail_once_and_then_answer() -> None:
    fake = FakeLlmProvider([LlmError("The AI is not available"), PreparedReply(text="Hi")])
    with pytest.raises(LlmError):
        await play(fake)
    pieces, _ = await play(fake)
    assert pieces == ["Hi"]
    assert len(fake.requests) == 2


async def test_running_out_of_replies() -> None:
    with pytest.raises(AssertionError, match="no prepared replies"):
        await play(FakeLlmProvider())
    fake = FakeLlmProvider(default=PreparedReply(text="Always"))
    assert (await play(fake))[0] == (await play(fake))[0] == ["Always"]
