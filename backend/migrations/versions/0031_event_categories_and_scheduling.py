"""Add event categories and scheduled publication timestamps."""

import sqlalchemy as sa
from alembic import op


revision = "0031_event_categories_and_scheduling"
down_revision = "0030_member_feature_apis"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("events"):
        return
    columns = {column["name"] for column in inspector.get_columns("events")}
    if "event_category" not in columns:
        op.add_column(
            "events",
            sa.Column("event_category", sa.String(length=100), nullable=False, server_default="General"),
        )
    if "scheduled_at" not in columns:
        op.add_column("events", sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True))
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("events")}
    if "ix_events_scheduled_at" not in indexes:
        op.create_index("ix_events_scheduled_at", "events", ["scheduled_at"])


def downgrade():
    # Keep scheduling data when moving the migration head backward.
    pass