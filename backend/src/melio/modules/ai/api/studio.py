"""Creator requests about their conversations (tasks 2.13 to 2.20)."""

from collections.abc import AsyncIterator
from typing import Annotated, Any, assert_never
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.sse import EventSourceResponse, ServerSentEvent

from melio.infra.context import RequestContext, context_opener
from melio.infra.dev_login import CurrentCreatorId
from melio.infra.errors import ErrorResponse
from melio.modules import brands, files
from melio.modules.ai.agent import ConceptSaved, TurnDone, TurnEvent, TurnFailed
from melio.modules.ai.api.schemas import (
    ConversationDetailOut,
    ConversationListOut,
    ConversationOut,
    MessageIn,
    MessageOut,
)
from melio.modules.ai.application import conversations, uploads
from melio.modules.ai.ports import TextPiece
from melio.modules.ai.turns import TurnRunner

router = APIRouter(prefix="/conversations", tags=["Studio: conversations"])

_NOT_FOUND: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse, "description": "`conversation_not_found`"}
}


def _stream_errors(conflict: str) -> dict[int | str, dict[str, Any]]:
    """For the requests that answer with a stream. Their errors come before it, as normal JSON,
    and FastAPI would describe them as part of the stream."""
    schema = {"$ref": f"#/components/schemas/{ErrorResponse.__name__}"}
    errors = {
        401: "`not_authenticated`",
        404: "`conversation_not_found`",
        409: conflict,
        422: "`invalid_request`, or `message_empty` when sending a message",
    }
    return {
        status: {"description": text, "content": {"application/json": {"schema": schema}}}
        for status, text in errors.items()
    }


@router.post(
    "",
    status_code=201,
    summary="Start a conversation",
    responses={
        403: {
            "model": ErrorResponse,
            "description": "`privacy_notice_not_accepted`: the creator has to accept it first",
        },
        404: {"model": ErrorResponse, "description": "`creator_not_found`"},
    },
)
async def start_conversation(ctx: RequestContext, creator_id: CurrentCreatorId) -> ConversationOut:
    """It has no body. The conversation is empty, with a new brand that is also empty: send the
    first message next. The brand is in `brand.id`.
    """
    return ConversationOut.from_domain(await conversations.start_conversation(ctx, creator_id))


@router.get("", summary="List my conversations")
async def list_conversations(
    ctx: RequestContext, creator_id: CurrentCreatorId
) -> ConversationListOut:
    """All of them, each with its brand in short, and without the messages."""
    found = await conversations.list_conversations(ctx, creator_id)
    return ConversationListOut(items=[ConversationOut.from_domain(c) for c in found])


@router.get("/{conversation_id}", summary="Reopen a conversation", responses=_NOT_FOUND)
async def open_conversation(
    request: Request, ctx: RequestContext, creator_id: CurrentCreatorId, conversation_id: UUID
) -> ConversationDetailOut:
    """With all its messages, to go on where it was left.

    If the connection was lost during a reply, `is_replying` says whether it is still being
    written. If the reply failed, `can_retry` says so.
    """
    # Asked first: if a reply ends meanwhile, the answer is "still replying" with the reply
    # already there, and never "finished" with the reply missing.
    turns: TurnRunner = request.app.state.turns
    is_replying = turns.is_replying(conversation_id)
    opened = await conversations.open_conversation(ctx, conversation_id, creator_id=creator_id)
    return ConversationDetailOut(
        **ConversationOut.from_domain(opened.found).model_dump(),
        messages=[MessageOut.from_domain(message) for message in opened.messages],
        is_replying=is_replying,
        can_retry=opened.is_unanswered and not is_replying,
    )


@router.post(
    "/{conversation_id}/files",
    status_code=201,
    summary="Attach a file and confirm that I have the rights to it",
    responses={
        **_NOT_FOUND,
        409: {
            "model": ErrorResponse,
            "description": "`too_many_files`: the conversation already has 10",
        },
        422: {
            "model": ErrorResponse,
            "description": "`rights_not_confirmed`, `file_empty`, `file_too_large`, "
            "`file_type_not_accepted` or `invalid_request`",
        },
    },
)
async def attach_file(
    request: Request,
    creator_id: CurrentCreatorId,
    conversation_id: UUID,
    file: Annotated[
        UploadFile, File(description="PNG, JPG, WebP, PDF, DOCX, TXT or MD, of up to 10 MB")
    ],
    rights_confirmed: Annotated[
        bool, Form(description="The creator confirms that they have the rights to the file")
    ],
) -> files.FileOut:
    """The assistant sees the file with the creator's next message.

    A file that cannot be read, such as a damaged one, is kept too: `problem` says why.
    """
    # One byte more than allowed is enough to know that it is too big.
    content = await file.read(files.MAX_FILE_SIZE + 1)
    attached = await uploads.attach_file(
        context_opener(request.app.state),
        request.app.state.storage,
        conversation_id,
        name=file.filename or "",
        content=content,
        rights_confirmed=rights_confirmed,
        creator_id=creator_id,
    )
    return files.FileOut.from_domain(attached)


async def _send_message(
    request: Request, creator_id: CurrentCreatorId, conversation_id: UUID, body: MessageIn
) -> AsyncIterator[TurnEvent]:
    """Saves the message before the stream begins, so mistakes get a normal error answer."""
    turns: TurnRunner = request.app.state.turns
    return await turns.send_message(conversation_id, body.text, creator_id=creator_id)


@router.post(
    "/{conversation_id}/messages",
    summary="Send a message and receive the reply as it is written",
    response_description="The stream of events described above",
    response_class=EventSourceResponse,
    responses=_stream_errors("`reply_in_progress`: the last one has not finished"),
)
async def send_message(
    events: Annotated[AsyncIterator[TurnEvent], Depends(_send_message)],
) -> AsyncIterator[ServerSentEvent]:
    """The answer is a stream of Server-Sent Events. Each one has a name in `event` and JSON in
    `data`:

    ```
    event: text
    data: {"text": "¡Hola! "}

    event: done
    data: {}
    ```

    | Event | Data | Meaning |
    |---|---|---|
    | `text` | `{"text": "..."}` | The next piece of the reply. Join them as they come. |
    | `concept_saved` | The brand, as `BrandOut` | The restaurant concept was saved or updated. |
    | `done` | `{}` | The reply is complete. |
    | `error` | As any other error, `ErrorResponse` | The reply failed. The message is kept. |

    The last event is always `done` or `error`. In an `error`, `details.can_retry` says whether
    asking again can help. A mistake in the request itself, such as an empty message, gets a
    normal error and no stream.

    If the connection is lost, the reply is still finished and saved: reopen the conversation to
    read it. Lines that begin with `:` only keep the connection open. In a browser, read the
    stream with `fetch`, because `EventSource` cannot send a message.
    """
    async for event in events:
        yield _to_sse(event)


async def _retry(
    request: Request, creator_id: CurrentCreatorId, conversation_id: UUID
) -> AsyncIterator[TurnEvent]:
    turns: TurnRunner = request.app.state.turns
    return await turns.retry(conversation_id, creator_id=creator_id)


@router.post(
    "/{conversation_id}/retry",
    summary="Answer the last message again after a failure",
    response_description="The same stream of events as when sending a message",
    response_class=EventSourceResponse,
    responses=_stream_errors("`nothing_to_retry` or `reply_in_progress`"),
)
async def retry_reply(
    events: Annotated[AsyncIterator[TurnEvent], Depends(_retry)],
) -> AsyncIterator[ServerSentEvent]:
    """Has no body, and does not repeat the creator's message. The answer is the same stream
    of events as when sending a message.
    """
    async for event in events:
        yield _to_sse(event)


def _to_sse(event: TurnEvent) -> ServerSentEvent:
    match event:
        case TextPiece(text):
            return ServerSentEvent(event="text", data={"text": text})
        case ConceptSaved(brand):
            return ServerSentEvent(event="concept_saved", data=brands.BrandOut.from_domain(brand))
        case TurnDone():
            return ServerSentEvent(event="done", data={})
        case TurnFailed(code, message, can_retry):
            details = {"can_retry": can_retry}
            return ServerSentEvent(
                event="error", data=ErrorResponse(code=code, message=message, details=details)
            )
        case _:
            assert_never(event)
