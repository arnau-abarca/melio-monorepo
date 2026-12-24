"""The migrations match the code (task 1.11)."""

from alembic import command
from alembic.config import Config

from melio.infra.settings import BACKEND_DIR, Settings


def test_migrations_match_the_tables_and_can_be_undone(settings: Settings) -> None:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["database_url"] = settings.resolved_database_url
    command.upgrade(config, "head")
    command.check(config)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
