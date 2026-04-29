"""Add user profile_image_path for VTO

Revision ID: 004
Revises: 003
Create Date: 2025-02-16

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("profile_image_path", sa.String(512), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "profile_image_path")
