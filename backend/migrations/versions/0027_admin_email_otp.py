"""Add administrator email OTP challenges and account email verification status."""
import sqlalchemy as sa
from alembic import op


revision = "0027_admin_email_otp"
down_revision = "0026_security_modules"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    user_columns = {column["name"] for column in inspector.get_columns("users")}
    if "email_verified_at" not in user_columns:
        op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
        op.create_index("ix_users_email_verified_at", "users", ["email_verified_at"])

    inspector = sa.inspect(bind)
    if not inspector.has_table("admin_email_otp_challenges"):
        op.create_table(
            "admin_email_otp_challenges",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("token_hash", sa.String(64), nullable=False),
            sa.Column("otp_hash", sa.String(255), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("recipient_email", sa.String(254), nullable=False),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("token_hash", name="uq_admin_email_otp_challenges_token_hash"),
        )
        op.create_index("ix_admin_email_otp_challenges_token_hash", "admin_email_otp_challenges", ["token_hash"])
        op.create_index("ix_admin_email_otp_challenges_user_id", "admin_email_otp_challenges", ["user_id"])
        op.create_index("ix_admin_email_otp_challenges_expires_at", "admin_email_otp_challenges", ["expires_at"])


def downgrade():
    pass
