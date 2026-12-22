"""Add class, section, and stream to event registrations."""

import sqlalchemy as sa
from alembic import op


revision = "0032_event_registration"
down_revision = "0031_event_categories_and_scheduling"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("event_registrations"):
        return
    columns = {column["name"] for column in inspector.get_columns("event_registrations")}
    if "class_name" not in columns:
        op.add_column("event_registrations", sa.Column("class_name", sa.String(length=80), nullable=True))
    if "section" not in columns:
        op.add_column("event_registrations", sa.Column("section", sa.String(length=80), nullable=True))
    if "stream" not in columns:
        op.add_column("event_registrations", sa.Column("stream", sa.String(length=20), nullable=True))


def downgrade():
    # Keep registration details when moving the migration head backward.
    pass