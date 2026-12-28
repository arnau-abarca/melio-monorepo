"""add generated images to files

Revision ID: 3458daee044b
Revises: 189e8744fb2e
"""

import sqlalchemy as sa
from alembic import op

revision: str = "3458daee044b"
down_revision: str | None = "189e8744fb2e"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Every file saved until now was attached by a creator.
    with op.batch_alter_table("files_files", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("is_generated", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.alter_column("rights_confirmed_at", existing_type=sa.DATETIME(), nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM files_files WHERE is_generated")  # they have no confirmed rights
    with op.batch_alter_table("files_files", schema=None) as batch_op:
        batch_op.alter_column("rights_confirmed_at", existing_type=sa.DATETIME(), nullable=False)
        batch_op.drop_column("is_generated")
