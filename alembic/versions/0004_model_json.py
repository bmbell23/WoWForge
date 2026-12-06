"""3D viewer payload for the character sheet

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("characters") as b:
        b.add_column(sa.Column("model_json", sa.Text))


def downgrade() -> None:
    with op.batch_alter_table("characters") as b:
        b.drop_column("model_json")
