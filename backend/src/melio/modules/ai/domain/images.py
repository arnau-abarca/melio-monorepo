"""The images of a brand that are waiting, being made or finished (task 5.4), and how many a
conversation can have (task 5.9)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from melio.kernel.errors import ConflictError

MAX_IMAGES = 40  # per conversation (FR-25)


class ImageKind(StrEnum):
    LOGO = "logo"
    MAIN = "main"
    PACKAGING = "packaging"
    DISH = "dish"


class ImageStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ImageProgress(StrEnum):
    """What people need to know: waiting and being made are the same for them."""

    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


@dataclass(slots=True, kw_only=True)
class ImageJob:
    """One image to make. It only changes with the methods below."""

    id: UUID
    conversation_id: UUID
    brand_id: UUID
    kind: ImageKind
    dish_id: UUID | None = None  # only for the image of a dish
    status: ImageStatus = ImageStatus.PENDING
    attempts: int = 0
    # Of all the attempts together, because a failed one can cost something too.
    cost_micro_usd: int = 0
    file_id: UUID | None = None  # once it succeeds
    error: str | None = None  # the code of the last failure, while it is failed
    created_at: datetime

    def __post_init__(self) -> None:
        if (self.kind is ImageKind.DISH) != (self.dish_id is not None):
            raise ValueError("The image of a dish needs its dish, and the others have none")

    @property
    def progress(self) -> ImageProgress:
        match self.status:
            case ImageStatus.SUCCEEDED:
                return ImageProgress.READY
            case ImageStatus.FAILED:
                return ImageProgress.FAILED
            case _:
                return ImageProgress.PENDING

    def start(self) -> None:
        self._must_be(ImageStatus.PENDING)
        self.status = ImageStatus.RUNNING
        self.attempts += 1

    def succeed(self, file_id: UUID, *, cost_micro_usd: int) -> None:
        self._must_be(ImageStatus.RUNNING)
        self.status = ImageStatus.SUCCEEDED
        self.file_id = file_id
        self.cost_micro_usd += cost_micro_usd

    def fail(self, error: str, *, cost_micro_usd: int) -> None:
        self._must_be(ImageStatus.RUNNING)
        self.status = ImageStatus.FAILED
        self.error = error
        self.cost_micro_usd += cost_micro_usd

    def retry(self) -> None:
        """The creator asks for it again. What the failed attempts cost stays."""
        self._must_be(ImageStatus.FAILED)
        self.status = ImageStatus.PENDING
        self.error = None

    def requeue(self) -> None:
        """The worker stopped halfway. The attempt still counts: it may have been paid for."""
        self._must_be(ImageStatus.RUNNING)
        self.status = ImageStatus.PENDING

    def _must_be(self, status: ImageStatus) -> None:
        if self.status is not status:
            raise ConflictError(f"This image is {self.status.value}", code="image_status_conflict")


def check_room(images: int, more: int) -> None:
    """`images` are the ones made and the ones on their way. Failed ones do not count."""
    if images + more > MAX_IMAGES:
        raise ConflictError(
            f"A conversation can have at most {MAX_IMAGES} images",
            code="too_many_images",
            details={"max_images": MAX_IMAGES, "left": max(MAX_IMAGES - images, 0)},
        )
