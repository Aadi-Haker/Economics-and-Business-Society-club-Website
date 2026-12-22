"""Add encrypted administrator MFA credentials and one-time challenges."""
import sqlalchemy as sa
from alembic import op


revision = "0025_administrator_mfa"
down_revision = "0024_restore_reset_tokens"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("admin_mfa_credentials"):
        op.create_table(
            "admin_mfa_credentials",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("secret_ciphertext", sa.String(length=512), nullable=False),
            sa.Column("enabled_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_counter", sa.BigInteger(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("user_id", name="uq_admin_mfa_credentials_user_id"),
        )
        op.create_index("ix_admin_mfa_credentials_user_id", "admin_mfa_credentials", ["user_id"])

    inspector = sa.inspect(bind)
    if not inspector.has_table("mfa_login_challenges"):
        op.create_table(
            "mfa_login_challenges",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("setup_secret_ciphertext", sa.String(length=512), nullable=True),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("token_hash", name="uq_mfa_login_challenges_token_hash"),
        )
        op.create_index("ix_mfa_login_challenges_user_id", "mfa_login_challenges", ["user_id"])
        op.create_index("ix_mfa_login_challenges_expires_at", "mfa_login_challenges", ["expires_at"])

    inspector = sa.inspect(bind)
    if not inspector.has_table("mfa_recovery_codes"):
        op.create_table(
            "mfa_recovery_codes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("code_hash", sa.String(length=64), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("code_hash", name="uq_mfa_recovery_codes_code_hash"),
        )
        op.create_index("ix_mfa_recovery_codes_user_id", "mfa_recovery_codes", ["user_id"])


def downgrade():
    # Keep enrolled credentials and recovery state rather than silently disabling MFA.
    pass