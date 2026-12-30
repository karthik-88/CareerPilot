"""Create CareerPilot application tables.

Revision ID: 20261229_01
Revises:
Create Date: 2026-12-29
"""

from alembic import op

from app.data.models import metadata

revision = "20261229_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    metadata.drop_all(bind=op.get_bind())
