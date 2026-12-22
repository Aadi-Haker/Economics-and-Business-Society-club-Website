"""Track ownership verification for member-directory email addresses."""
import sqlalchemy as sa
from alembic import op


revision = "0029_member_email_verification"
down_revision = "0028_admin_session_email_otp"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("members"):
        return
    columns = {column["name"] for column in inspector.get_columns("members")}
    if "email_verified_at" not in columns:
        op.add_column("members", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("members")}
    if "ix_members_email_verified_at" not in indexes:
        op.create_index("ix_members_email_verified_at", "members", ["email_verified_at"])


def downgrade():
    # Keep verification state during forward recovery.
    pass