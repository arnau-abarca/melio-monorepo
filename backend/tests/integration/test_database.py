"""Database conventions (tasks 1.10 and 1.11)."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import ForeignKey, MetaData, func, select
from sqlalchemy.exc import IntegrityError, InvalidRequestError, StatementError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, selectinload

from melio.infra.database import Database, RecordMixin, UtcDateTime


class SampleBase(DeclarativeBase):
    """Separate from the real tables, so migrations never see these."""

    metadata = MetaData()


class Parent(RecordMixin, SampleBase):
    __tablename__ = "sample_parents"
    name: Mapped[str]
    seen_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    children: Mapped[list[Child]] = relationship(back_populates="parent")


class Child(RecordMixin, SampleBase):
    __tablename__ = "sample_children"
    parent_id: Mapped[UUID] = mapped_column(ForeignKey("sample_parents.id"))
    parent: Mapped[Parent] = relationship(back_populates="children")


@pytest.fixture
async def db(tmp_path: Path) -> AsyncIterator[Database]:
    database = Database(f"sqlite+aiosqlite:///{tmp_path / 'new-folder' / 'sample.db'}")
    async with database.engine.begin() as connection:
        await connection.run_sync(SampleBase.metadata.create_all)
    yield database
    await database.dispose()


async def test_write_and_read_a_record(db: Database) -> None:
    async with db.transaction() as session:
        parent = Parent(name="one")
        session.add(parent)
    assert parent.name == "one"  # still usable after saving
    async with db.transaction() as session:
        found = await session.get(Parent, parent.id)
        assert found is not None
        assert found.id.version == 7
        assert found.created_at.tzinfo is UTC
        assert found.created_at == parent.created_at
        found.name = "two"
    assert found.updated_at > found.created_at


async def test_dates_are_stored_in_utc(db: Database) -> None:
    local = datetime(2026, 12, 24, 10, 0, tzinfo=timezone(timedelta(hours=1)))
    async with db.transaction() as session:
        session.add(Parent(name="one", seen_at=local))
    async with db.transaction() as session:
        seen = await session.scalar(select(Parent.seen_at))
    assert seen is not None
    assert seen.isoformat() == "2026-12-24T09:00:00+00:00"


async def test_dates_need_a_time_zone(db: Database) -> None:
    with pytest.raises(StatementError, match="time zone"):
        async with db.transaction() as session:
            session.add(Parent(name="one", seen_at=datetime(2026, 12, 24)))


async def test_a_failure_undoes_everything(db: Database) -> None:
    with pytest.raises(RuntimeError):
        async with db.transaction() as session:
            session.add(Parent(name="one"))
            await session.flush()
            raise RuntimeError
    async with db.transaction() as session:
        assert await session.scalar(select(func.count()).select_from(Parent)) == 0


async def test_foreign_keys_are_checked(db: Database) -> None:
    with pytest.raises(IntegrityError):
        async with db.transaction() as session:
            session.add(Child(parent_id=UUID(int=1)))


async def test_lazy_loading_is_refused(db: Database) -> None:
    async with db.transaction() as session:
        session.add(Parent(name="one", children=[Child()]))
    async with db.transaction() as session:
        parent = (await session.scalars(select(Parent))).one()
        with pytest.raises(InvalidRequestError, match="Lazy loading is off"):
            _ = parent.children
    async with db.transaction() as session:
        child = (await session.scalars(select(Child))).one()
        with pytest.raises(InvalidRequestError, match="Lazy loading is off"):
            _ = child.parent
    async with db.transaction() as session:
        query = select(Parent).options(selectinload(Parent.children))
        assert len((await session.scalars(query)).one().children) == 1
