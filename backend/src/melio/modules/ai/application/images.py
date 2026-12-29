"""Asking for the images of a brand (task 5.7), and making them (tasks 5.5 and 5.8)."""

import asyncio
from collections.abc import Coroutine, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from itertools import count
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.context import Context, OpenContext
from melio.infra.events import EventBus
from melio.kernel.errors import ConflictError
from melio.kernel.events import ActorType, DomainEvent
from melio.kernel.ids import IdGenerator
from melio.modules import brands, files, partners
from melio.modules.ai.application.image_requests import logo_request, photo_request
from melio.modules.ai.domain.conversation import Conversation
from melio.modules.ai.domain.images import MAX_IMAGES, ImageJob, ImageKind, ImageStatus, check_room
from melio.modules.ai.domain.pricing import image_cost_in_micro_usd
from melio.modules.ai.infrastructure.images import ImageJobRepository
from melio.modules.ai.infrastructure.repository import ConversationRepository
from melio.modules.ai.ports import GeneratedImage, ImageError, ImageGenerator, ImageRequest

logger = structlog.get_logger("melio.ai")

LOGO_OPTIONS = 3

_FILE_TYPES = {"image/png": files.FileType.PNG, "image/jpeg": files.FileType.JPG}


type Wanted = tuple[ImageKind, UUID | None]  # with its dish, if it is the image of one


def first_images(brand: brands.Brand) -> list[Wanted]:
    """What to make when the concept is accepted (FR-23).

    The logos go first, because the creator has to choose one.
    """
    logos = LOGO_OPTIONS if brand.logo_file_id is None else 0  # FR-24: they brought their own
    wanted: list[Wanted] = [(ImageKind.LOGO, None)] * logos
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
    await ask_for_images(session, ids, conversation, first_images(brand), event.occurred_at)


async def check_room_for_images(session: AsyncSession, conversation_id: UUID, more: int) -> None:
    """Call it in the transaction that adds or retries them, so that nobody gets in between."""
    check_room(await ImageJobRepository(session).count(conversation_id), more)


async def ask_for_images(
    session: AsyncSession,
    ids: IdGenerator,
    conversation: Conversation,
    wanted: Sequence[Wanted],
    now: datetime,
) -> list[ImageJob]:
    """The only way to add images, so that the limit always applies: either all fit or none is
    added. The worker makes them later."""
    await check_room_for_images(session, conversation.id, len(wanted))
    jobs = [
        ImageJob(
            id=ids.new_id(),
            conversation_id=conversation.id,
            brand_id=conversation.brand_id,
            kind=kind,
            dish_id=dish_id,
            created_at=now,
        )
        for kind, dish_id in wanted
    ]
    await ImageJobRepository(session).add(jobs)
    return jobs


async def request_images(
    ctx: Context,
    conversation_id: UUID,
    kind: ImageKind,
    *,
    dish_name: str | None = None,
    how_many: int = 1,
    creator_id: UUID,
) -> list[ImageJob]:
    """More images, besides the first ones. The earlier ones stay."""
    conversation = await ConversationRepository(ctx.session).get(
        conversation_id, creator_id=creator_id
    )
    brand = await brands.get_brand(ctx, conversation.brand_id, creator_id=creator_id)
    brand.check_editable()
    if brand.concept_accepted_at is None:
        raise ConflictError(
            "The creator has not accepted the written concept yet. Images come after that",
            code="concept_not_accepted",
        )
    if kind is ImageKind.PACKAGING and brand.identity.packaging_idea is None:
        raise ConflictError(
            "The brand has no packaging idea yet, and the image is made from it",
            code="packaging_idea_missing",
        )
    dish_id = brand.dish_named(dish_name).id if dish_name is not None else None
    return await ask_for_images(
        ctx.session, ctx.ids, conversation, [(kind, dish_id)] * how_many, ctx.clock.now()
    )


@dataclass(frozen=True, slots=True)
class BrandImage:
    job: ImageJob
    logo_number: int | None  # only of a logo


async def images_of_brand(ctx: Context, brand_id: UUID) -> list[BrandImage]:
    """In the order in which they were asked for. Check first whose brand it is.

    Logos are numbered, because that is how the creator and the agent refer to them. A number
    never changes, even if the logo fails or others are asked for later.
    """
    numbers = count(1)
    return [
        BrandImage(job, next(numbers) if job.kind is ImageKind.LOGO else None)
        for job in await ImageJobRepository(ctx.session).of_brand(brand_id)
    ]


async def generated_logos(ctx: Context, brand_id: UUID) -> tuple[UUID | None, ...]:
    """Their files: the first is of logo 1. None: not ready, or failed."""
    images = await images_of_brand(ctx, brand_id)
    return tuple(image.job.file_id for image in images if image.logo_number is not None)


async def choose_logo(
    ctx: Context, brand_id: UUID, file_id: UUID, *, creator_id: UUID
) -> brands.BrandView:
    """The creator does it. `brands` checks that the brand is theirs and that it can be this one."""
    made = [logo for logo in await generated_logos(ctx, brand_id) if logo is not None]
    view = await brands.choose_logo(
        ctx,
        brand_id,
        file_id,
        generated_logos=made,
        creator_id=creator_id,
        actor=ActorType.CREATOR,
    )
    await partners.record_creator_activity(ctx, creator_id)
    return view


async def images_left(ctx: Context, conversation_id: UUID) -> int:
    return max(MAX_IMAGES - await ImageJobRepository(ctx.session).count(conversation_id), 0)


async def retry_image(
    ctx: Context, brand_id: UUID, image_id: UUID, *, creator_id: UUID
) -> BrandImage:
    """Only a failed image (FR-26). The worker makes it again, from the brand as it is then."""
    brand = await brands.get_brand(ctx, brand_id, creator_id=creator_id)
    repository = ImageJobRepository(ctx.session)
    job = await repository.get(image_id, brand_id=brand.id)
    brand.check_editable()
    job.retry()
    await check_room_for_images(ctx.session, job.conversation_id, 1)  # it was not counted
    await repository.save(job)
    await partners.record_creator_activity(ctx, creator_id)
    return next(i for i in await images_of_brand(ctx, brand.id) if i.job.id == job.id)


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


async def fail_image(ctx: Context, job: ImageJob, error: str, *, cost_micro_usd: int = 0) -> None:
    """Nothing happens if the creator was deleted meanwhile: there is nowhere to save it."""
    repository = ImageJobRepository(ctx.session)
    if not await repository.exists(job.id):
        return
    saved = await repository.get(job.id, brand_id=job.brand_id)
    saved.fail(error, cost_micro_usd=cost_micro_usd)
    await repository.save(saved)
    creator_id = (await _conversation_of(ctx, job)).creator_id
    await _publish(ctx, "ImageFailed", saved, creator_id, error=error)


async def make_image(
    open_context: OpenContext, generator: ImageGenerator, storage: files.FileStorage, job: ImageJob
) -> None:
    """Makes the image of a job that was taken, and saves how it ended.

    No transaction is open while the image is made and stored, because it takes a while.
    """
    async with open_context() as ctx:
        if not await ImageJobRepository(ctx.session).exists(job.id):
            return  # the creator was deleted after the job was taken
        wanted = await _wanted_image(ctx, job)
        if wanted is None:
            # Such as a dish that was removed after accepting. Nothing is spent.
            await fail_image(ctx, job, "image_not_needed")
            return
    try:
        made = await generator.generate(wanted.request)
    except ImageError as error:
        cost = image_cost_in_micro_usd(generator.model, error.usage) if error.usage else 0
        async with open_context() as ctx:
            await fail_image(ctx, job, error.code, cost_micro_usd=cost)
        return
    await _even_if_stopped(_keep_or_fail(open_context, storage, job, wanted, made))


async def _even_if_stopped(work: Coroutine[Any, Any, None]) -> None:
    """Finishes the work before stopping, if the worker stops meanwhile. It must be short.

    Otherwise the image could be recorded as ready just when its file is deleted.
    """
    task = asyncio.create_task(work)
    try:
        await asyncio.shield(task)
    except asyncio.CancelledError:
        await asyncio.gather(task, return_exceptions=True)
        raise


async def _keep_or_fail(
    open_context: OpenContext,
    storage: files.FileStorage,
    job: ImageJob,
    wanted: _Wanted,
    made: GeneratedImage,
) -> None:
    cost = image_cost_in_micro_usd(made.model, made.usage)
    try:
        await _keep(open_context, storage, job, wanted, made, cost)
    except Exception as error:
        # It is already paid for, so its cost must count.
        logger.error("image_not_kept", error=type(error).__name__, job_id=str(job.id))
        async with open_context() as ctx:
            await fail_image(ctx, job, "internal_error", cost_micro_usd=cost)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Wanted:
    request: ImageRequest
    name: str  # of the file, without its ending
    creator_id: UUID


async def _wanted_image(ctx: Context, job: ImageJob) -> _Wanted | None:
    """From the brand as it is now, because it can change after it is accepted."""
    creator_id = (await _conversation_of(ctx, job)).creator_id
    brand = await brands.read_brand(ctx.session, job.brand_id, creator_id=creator_id)
    if job.kind is ImageKind.LOGO:
        jobs = await ImageJobRepository(ctx.session).of_brand(brand.id)
        logos = [other.id for other in jobs if other.kind is ImageKind.LOGO]
        request: ImageRequest | None = logo_request(brand, logos.index(job.id))
    else:
        request = photo_request(brand, job.kind, job.dish_id)
    if request is None:
        return None
    dish = next((dish for dish in brand.dishes if dish.id == job.dish_id), None)
    subject = dish.name if dish is not None else brand.identity.name
    parts = [subject.value] if subject is not None else []
    name = " - ".join([*parts, job.kind.value]).replace("/", "-").replace("\\", "-")
    return _Wanted(request=request, name=name, creator_id=creator_id)


async def _keep(
    open_context: OpenContext,
    storage: files.FileStorage,
    job: ImageJob,
    wanted: _Wanted,
    made: GeneratedImage,
    cost_micro_usd: int,
) -> None:
    location = await storage.save(made.data)
    try:
        async with open_context() as ctx:
            file_type = _FILE_TYPES[made.media_type]
            file = await files.add_generated_image(
                ctx,
                name=f"{wanted.name}.{file_type.value}",
                type=file_type,
                size=len(made.data),
                location=location,
                conversation_id=job.conversation_id,
                creator_id=wanted.creator_id,
            )
            repository = ImageJobRepository(ctx.session)
            saved = await repository.get(job.id, brand_id=job.brand_id)
            saved.succeed(file.id, cost_micro_usd=cost_micro_usd)
            await repository.save(saved)
            await _publish(ctx, "ImageGenerated", saved, wanted.creator_id, file_id=str(file.id))
    except BaseException:
        await storage.delete(location)  # otherwise nobody would ever find it
        raise


async def _conversation_of(ctx: Context, job: ImageJob) -> Conversation:
    return (await ConversationRepository(ctx.session).of_brands([job.brand_id]))[job.brand_id]


async def _publish(
    ctx: Context, event_type: str, job: ImageJob, creator_id: UUID, **details: str
) -> None:
    await ctx.publish(
        DomainEvent(
            type=event_type,
            record_type="image_job",
            record_id=job.id,
            creator_id=creator_id,
            actor_type=ActorType.SYSTEM,
            occurred_at=ctx.clock.now(),
            details={"brand_id": str(job.brand_id), "kind": job.kind.value, **details},
        )
    )
