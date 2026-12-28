"""Taking, making and finishing image jobs (task 5.5)."""

from melio.infra.context import Context, OpenContext
from melio.modules.ai.domain.images import ImageJob, ImageStatus
from melio.modules.ai.infrastructure.images import ImageJobRepository
from melio.modules.ai.ports import ImageGenerator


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
