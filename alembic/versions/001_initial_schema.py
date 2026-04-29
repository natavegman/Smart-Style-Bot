"""Initial schema: users, garments, occasions, outfits, outfit_garments

Revision ID: 001
Revises:
Create Date: 2025-02-15

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("telegram_id", sa.BigInteger(), nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("gender", sa.Enum("M", "F", "OTHER", name="gender"), nullable=True),
        sa.Column("full_body_photo_path", sa.String(512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_index(op.f("ix_users_telegram_id"), "users", ["telegram_id"], unique=True)

    op.create_table(
        "occasions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_occasions_slug"), "occasions", ["slug"], unique=True)

    op.create_table(
        "garments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("category", sa.Enum("top", "bottom", "shoes", "outerwear", "accessory", name="garmentcategory"), nullable=False),
        sa.Column("subcategory", sa.String(128), nullable=True),
        sa.Column("colors", sa.JSON(), nullable=True),
        sa.Column("size", sa.String(32), nullable=True),
        sa.Column("season", sa.Enum("all", "summer", "demi", "winter", name="garmentseason"), nullable=True),
        sa.Column("original_photo_path", sa.String(512), nullable=True),
        sa.Column("processed_photo_path", sa.String(512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_garments_user_id"), "garments", ["user_id"], unique=False)

    op.create_table(
        "outfits",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("occasion_id", sa.Integer(), nullable=True),
        sa.Column("is_manual", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["occasion_id"], ["occasions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_outfits_user_id"), "outfits", ["user_id"], unique=False)

    op.create_table(
        "outfit_garments",
        sa.Column("outfit_id", sa.Integer(), nullable=False),
        sa.Column("garment_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["garment_id"], ["garments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["outfit_id"], ["outfits.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("outfit_id", "garment_id"),
    )


def downgrade() -> None:
    op.drop_table("outfit_garments")
    op.drop_index(op.f("ix_outfits_user_id"), table_name="outfits")
    op.drop_table("outfits")
    op.drop_index(op.f("ix_garments_user_id"), table_name="garments")
    op.drop_table("garments")
    op.drop_index(op.f("ix_occasions_slug"), table_name="occasions")
    op.drop_table("occasions")
    op.drop_index(op.f("ix_users_telegram_id"), table_name="users")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
    op.execute("DROP TYPE IF EXISTS garmentseason")
    op.execute("DROP TYPE IF EXISTS garmentcategory")
    op.execute("DROP TYPE IF EXISTS gender")
