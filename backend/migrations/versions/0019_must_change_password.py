"""Ensure users have the password-change flag required by the current app.

Revision ID: 0019_must_change_password
Revises: 0018_account_ids_superadmin_passwords
"""
from alembic import op
import sqlalchemy as sa


revision = "0019_must_change_password"
down_revision = "0018_account_ids_superadmin_passwords"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("users"):
        columns = {column["name"] for column in inspector.get_columns("users")}
        if "must_change_password" not in columns:
            op.add_column(
                "users",
                sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()),
            )


def downgrade():
    # This compatibility migration may have found the column already present;
    # dropping it would destroy password-policy data on those installations.
    pass