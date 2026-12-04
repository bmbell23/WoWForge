"""lookup fields: realm slug, faction, avatar, profile link

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("characters") as b:
        b.add_column(sa.Column("realm_slug", sa.String(64)))
        b.add_column(sa.Column("faction", sa.String(16)))
        b.add_column(sa.Column("thumbnail_url", sa.String(255)))
        b.add_column(sa.Column("profile_url", sa.String(255)))


def downgrade() -> None:
    with op.batch_alter_table("characters") as b:
        for c in ("profile_url", "thumbnail_url", "faction", "realm_slug"):
            b.drop_column(c)
