"""Add soft deletion timestamp to user accounts.

Revision ID: 0009_user_account_deletion
Revises: 0008_rbac_scoped_workflows
"""
from alembic import op
import sqlalchemy as sa


revision = "0009_user_account_deletion"
down_revision = "0008_rbac_scoped_workflows"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("users"):
        return

    columns = {column["name"] for column in inspector.get_columns("users")}
    if "deleted_at" not in columns:
        op.add_column("users", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))

    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("users")}
    if "ix_users_deleted_at" not in indexes:
        op.create_index("ix_users_deleted_at", "users", ["deleted_at"])


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("users"):
        return

    indexes = {index["name"] for index in inspector.get_indexes("users")}
    if "ix_users_deleted_at" in indexes:
        op.drop_index("ix_users_deleted_at", table_name="users")
    columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    if "deleted_at" in columns:
        with op.batch_alter_table("users") as batch_op:
            batch_op.drop_column("deleted_at")