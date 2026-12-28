"""Asking for the images of a brand (task 5.7), and making them (task 5.5)."""

from functools import partial
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.context import Context, OpenContext
from melio.infra.events import EventBus
from melio.kernel.events import DomainEvent
from melio.kernel.ids import IdGenerator
from melio.modules import brands
from melio.modules.ai.domain.images import ImageJob, ImageKind, ImageStatus
from melio.modules.ai.infrastructure.images import ImageJobRepository
from melio.modules.ai.infrastructure.repository import ConversationRepository
from melio.modules.ai.ports import ImageGenerator

LOGO_OPTIONS = 3


def first_images(brand: brands.Brand) -> list[tuple[ImageKind, UUID | None]]:
    """What to make when the concept is accepted (FR-23), with the dish of each, if any.

    The logos go first, because the creator has to choose one.
    """
    logos = LOGO_OPTIONS if brand.logo_file_id is None else 0  # FR-24: they brought their own
    wanted: list[tuple[ImageKind, UUID | None]] = [(ImageKind.LOGO, None)] * logos
    wanted.append((ImageKind.MAIN, None))
    if brand.identity.packaging_idea is not None:
        wanted.append((ImageKind.PACKAGING, None))
    return wanted + [(ImageKind.DISH, dish.id) for dish in brand.dishes]


async def _ask_for_first_images(
    ids: IdGenerator, session: AsyncSession, event: DomainEvent
) -> None:
    """In the same transaction as the acceptance: either both are saved or neither. The worker
    finds the jobs a moment later."""
    if event.creator_id is None:
        return
    brand = await brands.read_brand(session, event.record_id, creator_id=event.creator_id)
    conversation = (await ConversationRepository(session).of_brands([brand.id]))[brand.id]
    await ImageJobRepository(session).add(
        ImageJob(
            id=ids.new_id(),
            conversation_id=conversation.id,
            brand_id=brand.id,
            kind=kind,
            dish_id=dish_id,
            created_at=event.occurred_at,
        )
        for kind, dish_id in first_images(brand)
    )


def register_subscribers(events: EventBus, ids: IdGenerator) -> None:
    events.subscribe("ConceptAccepted", partial(_ask_for_first_images, ids))


async def requeue_unfinished_images(ctx: Context) -> int:
    """When the worker starts, nobody is making the images that were left as running."""
    repository = ImageJobRepository(ctx.session)
    jobs = await repository.with_status(ImageStatus.RUNNING)
    for job in jobs:
        job.requeue()
        await repository.save(job)
    return len(jobs)


async def take_pending_images(ctx: Context, *, limit: int) -> list[ImageJob]:
    """The oldest ones, already marked as running, so that nobody else takes them."""
    repository = ImageJobRepository(ctx.session)
    jobs = await repository.with_status(ImageStatus.PENDING, limit=limit)
    for job in jobs:
        job.start()
        await repository.save(job)
    return jobs


async def fail_image(ctx: Context, job: ImageJob, error: str) -> None:
    repository = ImageJobRepository(ctx.session)
    saved = await repository.get(job.id, brand_id=job.brand_id)
    saved.fail(error, cost_micro_usd=0)
    await repository.save(saved)


async def make_image(open_context: OpenContext, generator: ImageGenerator, job: ImageJob) -> None:
    """Task 5.8 makes the image here. Until then it only fails, at no cost: nothing creates
    jobs yet (5.7)."""
    async with open_context() as ctx:
        await fail_image(ctx, job, "image_unavailable")
