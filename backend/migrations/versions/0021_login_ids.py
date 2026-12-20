"""Ensure administrator login IDs are stored and unique.

Revision ID: 0021_login_ids
Revises: 0020_permanent_admin_passwords
"""
import sqlalchemy as sa
from alembic import op


revision = "0021_login_ids"
down_revision = "0020_permanent_admin_passwords"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("users"):
        return

    columns = {column["name"] for column in inspector.get_columns("users")}
    if "login_id" not in columns:
        op.add_column("users", sa.Column("login_id", sa.String(length=40), nullable=True))

    indexes = sa.inspect(bind).get_indexes("users")
    has_unique_login_id = any(
        index.get("unique") and index.get("column_names") == ["login_id"]
        for index in indexes
    )
    index_names = {index.get("name") for index in indexes}
    if bind.dialect.name == "sqlite":
        index_names.update(
            row[1] for row in bind.exec_driver_sql("PRAGMA index_list('users')").all()
        )
    if not has_unique_login_id and "uq_users_login_id_ci" not in index_names:
        op.create_index("uq_users_login_id_ci", "users", ["login_id"], unique=True)


def downgrade():
    # Keep account IDs when rolling back application releases.
    pass