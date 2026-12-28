"""The sockets for a conversation model (task 2.5) and an image generator (task 5.1). Nothing
here belongs to a vendor.

A conversation is only ever added to. Earlier messages must be sent again exactly as they
were: the model can reject an altered history, and an unchanged one costs much less.
"""

from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal, Protocol, Self
from uuid import UUID

from melio.kernel.errors import DomainError


@dataclass(frozen=True, slots=True)
class CreatorMessage:
    text: str
    # The files that came with it. Their contents are in `TurnRequest.files`.
    files: tuple[UUID, ...] = ()


@dataclass(frozen=True, slots=True)
class SystemNote:
    """Information from our own code, such as the current state of the brand.

    It goes right after a creator message or action results, and it stays in the history.
    """

    text: str


@dataclass(frozen=True, slots=True)
class AgentReply:
    """A reply, exactly as the provider returned it. Only the provider reads `content` and
    `origin`."""

    content: tuple[Mapping[str, Any], ...]
    text: str = ""  # what the creator reads
    origin: str = ""  # identifies the model, instructions and actions that produced it


@dataclass(frozen=True, slots=True)
class ActionResult:
    call_id: str
    content: str
    is_error: bool = False


@dataclass(frozen=True, slots=True)
class ActionResults:
    """The results of all the actions in the previous reply, together."""

    results: tuple[ActionResult, ...]


@dataclass(frozen=True, slots=True)
class ImageContent:
    data: bytes
    media_type: Literal["image/webp"] = "image/webp"


@dataclass(frozen=True, slots=True)
class PdfContent:
    data: bytes


@dataclass(frozen=True, slots=True)
class TextContent:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AttachedFile:
    """Something that the creator attached. It is untrusted: anybody may have written it.

    The label is ours and says so. It goes before the content and never inside it.
    """

    label: str
    content: ImageContent | PdfContent | TextContent | None  # None: it cannot be read


type HistoryItem = CreatorMessage | SystemNote | AgentReply | ActionResults


@dataclass(frozen=True, slots=True)
class ActionDefinition:
    """An action the agent may ask for. `input_schema` is a JSON Schema."""

    name: str
    description: str
    input_schema: Mapping[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnRequest:
    instructions: str
    history: tuple[HistoryItem, ...]
    actions: tuple[ActionDefinition, ...] = ()
    files: Mapping[UUID, AttachedFile] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class TextPiece:
    text: str


@dataclass(frozen=True, slots=True)
class ActionCall:
    """What the agent asks for. The input is not checked yet, so never trust it."""

    id: str
    name: str
    input: Mapping[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenUsage:
    """Four separate counts, because each has its own price."""

    input_tokens: int = 0  # new, neither saved for reuse nor reused
    cache_write_tokens: int = 0  # new, and saved for reuse
    cache_read_tokens: int = 0  # reused history
    output_tokens: int = 0

    def __add__(self, other: Self) -> Self:
        return type(self)(
            input_tokens=self.input_tokens + other.input_tokens,
            cache_write_tokens=self.cache_write_tokens + other.cache_write_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
        )


class StopReason(StrEnum):
    DONE = "done"
    ACTIONS = "actions"  # waiting for the results of its actions
    TOO_LONG = "too_long"  # cut off at the length limit
    REFUSED = "refused"
    OTHER = "other"


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnResult:
    """Always the last thing in the stream."""

    reply: AgentReply
    # Only filled in when the reason is ACTIONS: a reply that was cut off runs nothing.
    action_calls: tuple[ActionCall, ...]
    usage: TokenUsage
    stop_reason: StopReason
    model: str


class LlmError(DomainError):
    """The provider failed. The message is safe to show and has no provider details."""

    default_code = "ai_unavailable"


class LlmFileError(LlmError):
    """The provider cannot open a file, although we could. Sending it again would fail again."""

    default_code = "ai_file_not_accepted"


class LlmProvider(Protocol):
    @property
    def model(self) -> str: ...

    def stream_turn(self, request: TurnRequest) -> AsyncIterator[TextPiece | TurnResult]:
        """Pieces of text as they are written, then one `TurnResult`. Raises `LlmError`."""
        ...


class ImageShape(StrEnum):
    SQUARE = "square"
    LANDSCAPE = "landscape"  # 4:3


@dataclass(frozen=True, slots=True, kw_only=True)
class ImageRequest:
    """One image. Everything the generator knows is here, so no contact details go in it."""

    prompt: str
    shape: ImageShape
    transparent_background: bool = False  # for logos. The image is then a PNG


@dataclass(frozen=True, slots=True, kw_only=True)
class ImageUsage:
    """Separate counts, because each has its own price."""

    input_tokens: int = 0
    text_output_tokens: int = 0  # what the model thinks or writes besides the image
    image_output_tokens: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class GeneratedImage:
    data: bytes
    media_type: Literal["image/png", "image/jpeg"]
    usage: ImageUsage
    model: str


class ImageError(DomainError):
    """The image could not be made. The message is safe to show and has no provider details."""

    default_code = "image_unavailable"

    def __init__(
        self, message: str, *, code: str | None = None, usage: ImageUsage | None = None
    ) -> None:
        super().__init__(message, code=code)
        self.usage = usage  # a failed image can cost something too


class ImageGenerator(Protocol):
    @property
    def model(self) -> str: ...

    async def generate(self, request: ImageRequest) -> GeneratedImage:
        """Takes 10 to 25 seconds with a real provider. Raises `ImageError`."""
        ...
