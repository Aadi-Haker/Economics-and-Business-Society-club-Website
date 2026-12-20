"""Restore the password-reset token table when the migration marker is ahead of the schema."""
import sqlalchemy as sa
from alembic import op


revision = "0024_restore_reset_tokens"
down_revision = "0023_superadmin_managed_accounts"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("password_reset_tokens"):
        op.create_table(
            "password_reset_tokens",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        inspector = sa.inspect(bind)

    indexes = {index["name"] for index in inspector.get_indexes("password_reset_tokens")}
    for name, columns, unique in (
        ("ix_password_reset_tokens_user_id", ["user_id"], False),
        ("ix_password_reset_tokens_token_hash", ["token_hash"], True),
        ("ix_password_reset_tokens_expires_at", ["expires_at"], False),
    ):
        if name not in indexes:
            op.create_index(name, "password_reset_tokens", columns, unique=unique)


def downgrade():
    pass