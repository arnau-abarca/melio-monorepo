"""The migrations match the code (task 1.11)."""

import sqlite3
from contextlib import closing
from pathlib import Path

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


def test_brands_saved_before_the_details_existed_are_kept(
    settings: Settings, tmp_path: Path
) -> None:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["database_url"] = settings.resolved_database_url
    command.upgrade(config, "75d72cb3a4f6")
    with closing(sqlite3.connect(tmp_path / "test.db")) as connection, connection:
        connection.execute(
            "INSERT INTO brands_brands (id, creator_id, status, original_words, city_from_profile,"
            " created_at, updated_at) VALUES ('1', '2', 'draft', '[\"tacos\"]', 1,"
            " '2026-12-24 09:00:00', '2026-12-24 09:00:00')"
        )
    command.upgrade(config, "head")
    with closing(sqlite3.connect(tmp_path / "test.db")) as connection:
        rows = connection.execute(
            "SELECT original_words, estimated_fields, name, colors, desired_earnings_not_sure"
            " FROM brands_brands"
        ).fetchall()
    assert rows == [('["tacos"]', "[]", None, None, None)]
