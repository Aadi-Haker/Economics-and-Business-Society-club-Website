"""Persist replies to contact messages.

Revision ID: 0007_contact_replies
Revises: 0006_platform_support
"""
from alembic import op

from app.models import ContactReply


revision = "0007_contact_replies"
down_revision = "0006_platform_support"
branch_labels = None
depends_on = None


def upgrade():
    ContactReply.__table__.create(bind=op.get_bind(), checkfirst=True)


def downgrade():
    ContactReply.__table__.drop(bind=op.get_bind(), checkfirst=True)