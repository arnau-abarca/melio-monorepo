"""Saves and loads image jobs (task 5.4)."""

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from melio.kernel.errors import NotFoundError
from melio.modules.ai.domain.images import ImageJob, ImageKind, ImageStatus
from melio.modules.ai.infrastructure.tables import ImageJobRecord


class ImageJobRepository:
    """It does not know about creators: check first that the brand belongs to them."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, jobs: Iterable[ImageJob]) -> None:
        for job in jobs:
            record = ImageJobRecord(
                id=job.id,
                conversation_id=job.conversation_id,
                brand_id=job.brand_id,
                kind=job.kind.value,
                dish_id=job.dish_id,
                created_at=job.created_at,
            )
            _fill(record, job)
            self._session.add(record)
        await self._session.flush()

    async def save(self, job: ImageJob) -> None:
        _fill(await self._record(job.id, job.brand_id), job)
        await self._session.flush()

    async def get(self, job_id: UUID, *, brand_id: UUID) -> ImageJob:
        """The image of another brand is "not found"."""
        return _to_job(await self._record(job_id, brand_id))

    async def exists(self, job_id: UUID) -> bool:
        """Not any more if the creator was deleted while the image was being made."""
        return await self._session.get(ImageJobRecord, job_id) is not None

    async def of_brand(self, brand_id: UUID) -> list[ImageJob]:
        """In the order in which they were asked for."""
        query = (
            select(ImageJobRecord)
            .where(ImageJobRecord.brand_id == brand_id)
            .order_by(ImageJobRecord.id)
        )
        return [_to_job(record) for record in await self._session.scalars(query)]

    async def with_status(self, status: ImageStatus, *, limit: int | None = None) -> list[ImageJob]:
        """Of all the brands, the oldest first. For the worker."""
        query = (
            select(ImageJobRecord)
            .where(ImageJobRecord.status == status.value)
            .order_by(ImageJobRecord.id)
            .limit(limit)
        )
        return [_to_job(record) for record in await self._session.scalars(query)]

    async def count(self, conversation_id: UUID) -> int:
        """The ones made and the ones on their way, but not the failed ones."""
        total = await self._session.scalar(
            select(func.count()).where(
                ImageJobRecord.conversation_id == conversation_id,
                ImageJobRecord.status != ImageStatus.FAILED.value,
            )
        )
        return total or 0

    async def total_cost_micro_usd(self, conversation_id: UUID) -> int:
        total = await self._session.scalar(
            select(func.sum(ImageJobRecord.cost_micro_usd)).where(
                ImageJobRecord.conversation_id == conversation_id
            )
        )
        return int(total or 0)

    async def costs_micro_usd(self) -> dict[UUID, int]:
        """Of every conversation with images."""
        query = select(
            ImageJobRecord.conversation_id, func.sum(ImageJobRecord.cost_micro_usd)
        ).group_by(ImageJobRecord.conversation_id)
        return {one: int(cost) for one, cost in await self._session.execute(query)}

    async def _record(self, job_id: UUID, brand_id: UUID) -> ImageJobRecord:
        record = await self._session.get(ImageJobRecord, job_id)
        if record is None or record.brand_id != brand_id:
            raise NotFoundError("This image does not exist", code="image_not_found")
        return record


def _fill(record: ImageJobRecord, job: ImageJob) -> None:
    # What the image is of never changes.
    record.status = job.status.value
    record.attempts = job.attempts
    record.cost_micro_usd = job.cost_micro_usd
    record.file_id = job.file_id
    record.error = job.error


def _to_job(record: ImageJobRecord) -> ImageJob:
    return ImageJob(
        id=record.id,
        conversation_id=record.conversation_id,
        brand_id=record.brand_id,
        kind=ImageKind(record.kind),
        dish_id=record.dish_id,
        status=ImageStatus(record.status),
        attempts=record.attempts,
        cost_micro_usd=record.cost_micro_usd,
        file_id=record.file_id,
        error=record.error,
        created_at=record.created_at,
    )
