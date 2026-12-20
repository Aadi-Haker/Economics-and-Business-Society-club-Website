"""Add durable registration email OTP records."""

from alembic import op
import sqlalchemy as sa


revision = "0011_email_otp_verification"
down_revision = "0010_activity_log_metadata"
branch_labels = None
depends_on = None


def upgrade():
    # The initial legacy migration uses Base.metadata.create_all(), so on a
    # fresh database it may have created this newest table ahead of revision
    # history. Existing deployed databases still receive it here.
    if sa.inspect(op.get_bind()).has_table("email_verifications"):
        return
    op.create_table(
        "email_verifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("otp_hash", sa.String(length=255), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("grant_hash", sa.String(length=64), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_email_verifications_email", "email_verifications", ["email"], unique=True)
    op.create_index("ix_email_verifications_expires_at", "email_verifications", ["expires_at"])
    op.create_index("ix_email_verifications_grant_hash", "email_verifications", ["grant_hash"], unique=True)
    op.create_index("ix_email_verifications_email_created", "email_verifications", ["email", "created_at"])


def downgrade():
    op.drop_index("ix_email_verifications_email_created", table_name="email_verifications")
    op.drop_index("ix_email_verifications_grant_hash", table_name="email_verifications")
    op.drop_index("ix_email_verifications_expires_at", table_name="email_verifications")
    op.drop_index("ix_email_verifications_email", table_name="email_verifications")
    op.drop_table("email_verifications")
