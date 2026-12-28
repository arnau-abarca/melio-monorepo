"""How an image job changes (task 5.4)."""

from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest

from melio.kernel.errors import ConflictError
from melio.modules.ai.domain.images import ImageJob, ImageKind, ImageStatus

NOW = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)


def job(kind: ImageKind = ImageKind.LOGO, dish_id: UUID | None = None) -> ImageJob:
    return ImageJob(
        id=uuid7(),
        conversation_id=uuid7(),
        brand_id=uuid7(),
        kind=kind,
        dish_id=dish_id,
        created_at=NOW,
    )


def test_a_successful_image() -> None:
    logo, file_id = job(), uuid7()
    assert (logo.status, logo.attempts) == (ImageStatus.PENDING, 0)
    logo.start()
    assert (logo.status, logo.attempts) == (ImageStatus.RUNNING, 1)
    logo.succeed(file_id, cost_micro_usd=49_000)
    assert (logo.status, logo.file_id) == (ImageStatus.SUCCEEDED, file_id)
    assert (logo.cost_micro_usd, logo.error) == (49_000, None)


def test_a_failed_image_can_cost_something() -> None:
    logo = job()
    logo.start()
    logo.fail("image_refused", cost_micro_usd=100)
    assert (logo.status, logo.error) == (ImageStatus.FAILED, "image_refused")
    assert (logo.cost_micro_usd, logo.file_id) == (100, None)


def test_changes_out_of_order_are_refused() -> None:
    logo = job()
    with pytest.raises(ConflictError):
        logo.succeed(uuid7(), cost_micro_usd=0)
    with pytest.raises(ConflictError):
        logo.fail("image_unavailable", cost_micro_usd=0)
    logo.start()
    with pytest.raises(ConflictError):
        logo.start()  # two workers never make the same image
    logo.succeed(uuid7(), cost_micro_usd=0)
    with pytest.raises(ConflictError):
        logo.fail("image_unavailable", cost_micro_usd=0)


def test_only_the_image_of_a_dish_has_a_dish() -> None:
    assert job(ImageKind.DISH, uuid7()).dish_id is not None
    with pytest.raises(ValueError, match="needs its dish"):
        job(ImageKind.DISH)
    with pytest.raises(ValueError, match="needs its dish"):
        job(ImageKind.LOGO, uuid7())
