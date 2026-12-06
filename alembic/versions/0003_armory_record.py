"""armory record: ruleset slug, guild, gearscore, render and the full JSON

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

COLUMNS = [
    ("ruleset_slug", sa.String(16)),
    ("guild", sa.String(64)),
    ("gearscore", sa.Integer),
    ("render_url", sa.String(255)),
    ("armory_json", sa.Text),
]


def upgrade() -> None:
    with op.batch_alter_table("characters") as b:
        for name, type_ in COLUMNS:
            b.add_column(sa.Column(name, type_))


def downgrade() -> None:
    with op.batch_alter_table("characters") as b:
        for name, _ in reversed(COLUMNS):
            b.drop_column(name)
