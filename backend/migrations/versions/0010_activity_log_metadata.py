"""Add structured metadata to activity records.

Revision ID: 0010_activity_log_metadata
Revises: 0009_user_account_deletion
"""
from alembic import op
import sqlalchemy as sa


revision = "0010_activity_log_metadata"
down_revision = "0009_user_account_deletion"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("activity_logs"):
        return
    columns = {column["name"] for column in inspector.get_columns("activity_logs")}
    if "metadata_json" not in columns:
        op.add_column(
            "activity_logs",
            sa.Column("metadata_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        )


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("activity_logs") and "metadata_json" in {
        column["name"] for column in inspector.get_columns("activity_logs")
    }:
        with op.batch_alter_table("activity_logs") as batch_op:
            batch_op.drop_column("metadata_json")