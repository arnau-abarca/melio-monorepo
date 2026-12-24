"""Database access (task 1.10, choice C12).

Conventions:
- One session and one transaction per request: saved if it succeeds, undone if it fails.
- Objects stay usable after saving (`expire_on_commit=False`).
- No lazy loading: related data is loaded explicitly, for example with `selectinload`.
- Each table name starts with its module name, such as `partners_creators`.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID, uuid7

from fastapi import Depends, Request
from sqlalchemy import DateTime, Dialect, MetaData, event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, ORMExecuteState, Session, mapped_column
from sqlalchemy.types import TypeDecorator


class UtcDateTime(TypeDecorator[datetime]):
    """Always UTC and always with a time zone, which SQLite does not keep by itself."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("Dates must have a time zone")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    # Named constraints, so later migrations can change them on SQLite too.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_N_label)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class RecordMixin:
    """The columns every table has. Use cases may set them from the ID and clock ports."""

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7, sort_order=-1)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utc_now, sort_order=100)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, default=_utc_now, onupdate=_utc_now, sort_order=101
    )


def create_engine(url: str, *, foreign_keys: bool = True) -> AsyncEngine:
    """An engine for the given address. Only migrations switch foreign keys off."""
    parsed = make_url(url)
    # hide_parameters: a database error must not write personal data to the log
    engine = create_async_engine(parsed, hide_parameters=True)
    if parsed.get_backend_name() == "sqlite":
        if parsed.database and parsed.database != ":memory:":
            Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)

        @event.listens_for(engine.sync_engine, "connect")
        def on_connect(connection: Any, _: Any) -> None:
            # We send BEGIN ourselves (below), so that table changes can be undone too.
            connection.isolation_level = None
            cursor = connection.cursor()
            cursor.execute(f"PRAGMA foreign_keys={'ON' if foreign_keys else 'OFF'}")
            cursor.close()

        @event.listens_for(engine.sync_engine, "begin")
        def on_begin(connection: Any) -> None:
            # IMMEDIATE: transactions queue for their turn. With a plain BEGIN, two that read
            # and then write at the same moment make one fail with "database is locked".
            # So keep transactions short, and never wait for an AI provider inside one.
            connection.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


class _NoLazyLoadingSession(Session):
    pass


@event.listens_for(_NoLazyLoadingSession, "do_orm_execute")
def _refuse_lazy_loading(state: ORMExecuteState) -> None:
    if state.is_select and state.lazy_loaded_from is not None:
        raise InvalidRequestError(
            f"Lazy loading is off: load the relationships of "
            f"{state.lazy_loaded_from.class_.__name__} explicitly, for example with selectinload"
        )


class Database:
    def __init__(self, url: str) -> None:
        self.engine = create_engine(url)
        self._sessions = async_sessionmaker(
            self.engine, expire_on_commit=False, sync_session_class=_NoLazyLoadingSession
        )

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        """A session that is saved at the end, or undone if anything fails."""
        async with self._sessions.begin() as session:
            yield session

    async def dispose(self) -> None:
        await self.engine.dispose()


async def _request_session(request: Request) -> AsyncIterator[AsyncSession]:
    database: Database = request.app.state.database
    async with database.transaction() as session:
        yield session


# scope="function" saves before the response is sent, so a creator is never told that
# something was saved when it was not.
DbSession = Annotated[AsyncSession, Depends(_request_session, scope="function")]
