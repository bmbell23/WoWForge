"""WoW Forever is realmless: name + surname per region, plus ruleset/faction/avatar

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
    # Rows from 0001 have no surname: keep them, with an empty one, so nothing is lost.
    with op.batch_alter_table("characters") as b:
        b.drop_constraint("uq_character", type_="unique")
        b.add_column(sa.Column("surname", sa.String(32), nullable=False, server_default=""))
        b.add_column(sa.Column("ruleset", sa.String(32)))
        b.add_column(sa.Column("faction", sa.String(16)))
        b.add_column(sa.Column("thumbnail_url", sa.String(255)))
        b.drop_column("realm")
        b.create_unique_constraint("uq_character", ["region", "name", "surname"])


def downgrade() -> None:
    with op.batch_alter_table("characters") as b:
        b.drop_constraint("uq_character", type_="unique")
        b.add_column(sa.Column("realm", sa.String(64), nullable=False, server_default=""))
        for c in ("thumbnail_url", "faction", "ruleset", "surname"):
            b.drop_column(c)
        b.create_unique_constraint("uq_character", ["region", "realm", "name"])
