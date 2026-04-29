"""Simplified async schema: users, garments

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
    # Удаляем старые таблицы (порядок важен из-за FK)
    op.drop_table("outfit_garments")
    op.drop_table("outfits")
    op.drop_table("garments")
    op.drop_table("occasions")
    op.drop_table("users")

    # Удаляем старые enum types
    op.execute("DROP TYPE IF EXISTS garmentseason")
    op.execute("DROP TYPE IF EXISTS garmentcategory")
    op.execute("DROP TYPE IF EXISTS gender")

    # Новая таблица users (упрощённая)
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_telegram_id"), "users", ["telegram_id"], unique=True)

    # Новая таблица garments (упрощённая)
    op.create_table(
        "garments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("image_path", sa.String(512), nullable=False),
        sa.Column("category", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_garments_user_id"), "garments", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_garments_user_id"), table_name="garments")
    op.drop_table("garments")
    op.drop_index(op.f("ix_users_telegram_id"), table_name="users")
    op.drop_table("users")
