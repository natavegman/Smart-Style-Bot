"""Add user physical params: height, weight, chest, waist, hips, clothing_size

Revision ID: 002
Revises: 001
Create Date: 2025-02-15

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("height", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("weight", sa.Float(), nullable=True))
    op.add_column("users", sa.Column("chest", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("waist", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("hips", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("clothing_size", sa.String(8), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "clothing_size")
    op.drop_column("users", "hips")
    op.drop_column("users", "waist")
    op.drop_column("users", "chest")
    op.drop_column("users", "weight")
    op.drop_column("users", "height")
