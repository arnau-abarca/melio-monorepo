"""Runs database migrations (task 1.11), using the application settings."""

import asyncio
import importlib
import pkgutil
from typing import Any, Literal

from alembic import context
from sqlalchemy import Connection

import melio
from melio.infra.database import Base, UtcDateTime, create_engine
from melio.infra.settings import get_settings

# Load every module, so that no table can be forgotten.
for module in pkgutil.walk_packages(melio.__path__, "melio."):
    importlib.import_module(module.name)


def render_item(kind: str, item: Any, _: Any) -> str | Literal[False]:
    """Keep migrations independent of application code."""
    if kind == "type" and isinstance(item, UtcDateTime):
        return "sa.DateTime(timezone=True)"
    return False


def run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_as_batch=True,  # SQLite changes a table by rebuilding it
        render_item=render_item,
        transactional_ddl=True,  # a failed migration leaves nothing half done
    )
    with context.begin_transaction():
        context.run_migrations()
        if connection.dialect.name == "sqlite":
            broken = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
            if broken:
                raise RuntimeError(f"The migration broke {len(broken)} links between tables")


async def main() -> None:
    url = context.config.attributes.get("database_url") or get_settings().resolved_database_url
    # Foreign keys are off here: rebuilding a table would otherwise delete linked records.
    engine = create_engine(url, foreign_keys=False)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported")
asyncio.run(main())
