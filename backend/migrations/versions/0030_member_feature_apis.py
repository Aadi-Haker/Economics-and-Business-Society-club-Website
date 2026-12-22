"""Add identity, short URL, chat, user file, and booking API tables."""

from alembic import op

from app.database import Base
from app import models


revision = "0030_member_feature_apis"
down_revision = "0029_member_email_verification"
branch_labels = None
depends_on = None


FEATURE_TABLES = (
    "api_token_sessions",
    "account_verification_links",
    "short_urls",
    "short_url_clicks",
    "chat_conversations",
    "chat_participants",
    "chat_messages",
    "chat_socket_tickets",
    "stored_files",
    "booking_slots",
    "bookings",
)


def upgrade():
    tables = [Base.metadata.tables[table_name] for table_name in FEATURE_TABLES]
    Base.metadata.create_all(bind=op.get_bind(), tables=tables, checkfirst=True)


def downgrade():
    # Keep user-authored messages, links, file metadata, and bookings on downgrade.
    pass