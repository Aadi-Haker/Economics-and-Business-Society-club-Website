"""Mark sessions that completed staff MFA."""

import sqlalchemy as sa
from alembic import op


revision = "0033_staff_session_mfa"
down_revision = "0032_event_registration"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("admin_sessions"):
        return
    columns = {column["name"] for column in inspector.get_columns("admin_sessions")}
    if "mfa_verified_at" not in columns:
        op.add_column("admin_sessions", sa.Column("mfa_verified_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    # Keep the authentication marker if the application is rolled back.
    pass