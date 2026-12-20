"""Remove the example events seeded by the initial events migration.

Revision ID: 0012_remove_seeded_events
Revises: 0011_email_otp_verification
"""
import sqlalchemy as sa
from alembic import op


revision = "0012_remove_seeded_events"
down_revision = "0011_email_otp_verification"
branch_labels = None
depends_on = None


SEEDED_EVENT_SLUGS = (
    "annual-community-blood-donation-health-camp",
    "youth-leadership-career-bootcamp",
    "green-city-tree-plantation-drive",
    "winter-warmth-blanket-distribution",
)


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("events"):
        return

    events = sa.Table("events", sa.MetaData(), autoload_with=bind)
    event_ids = bind.execute(
        sa.select(events.c.id).where(events.c.slug.in_(SEEDED_EVENT_SLUGS))
    ).scalars().all()
    if not event_ids:
        return

    for table_name in ("event_tasks", "event_approvals", "event_registrations", "event_assignments"):
        if inspector.has_table(table_name):
            table = sa.Table(table_name, sa.MetaData(), autoload_with=bind)
            bind.execute(sa.delete(table).where(table.c.event_id.in_(event_ids)))

    bind.execute(sa.delete(events).where(events.c.id.in_(event_ids)))


def downgrade():
    # Removed event content and registrations cannot be safely reconstructed.
    pass