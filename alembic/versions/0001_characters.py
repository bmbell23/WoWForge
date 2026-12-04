"""characters table

Revision ID: 0001
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "characters",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(32), nullable=False),
        sa.Column("realm", sa.String(64), nullable=False),
        sa.Column("region", sa.String(4), nullable=False),
        sa.Column("character_class", sa.String(32)),
        sa.Column("race", sa.String(32)),
        sa.Column("spec", sa.String(32)),
        sa.Column("level", sa.Integer),
        sa.Column("item_level", sa.Integer),
        sa.Column("notes", sa.Text),
        sa.Column("last_synced_at", sa.DateTime),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("region", "realm", "name", name="uq_character"),
    )


def downgrade() -> None:
    op.drop_table("characters")
