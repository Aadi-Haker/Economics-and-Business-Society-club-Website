"""Add generic website content and soft deletion for members/events.

Revision ID: 0005_site_content
Revises: 0004_password_reset_tokens
"""
from alembic import op
import sqlalchemy as sa


revision = "0005_site_content"
down_revision = "0004_password_reset_tokens"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for table_name in ("members", "events"):
        if table_name in inspector.get_table_names() and "deleted_at" not in {
            column["name"] for column in inspector.get_columns(table_name)
        }:
            op.add_column(table_name, sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
            op.create_index(f"ix_{table_name}_deleted_at", table_name, ["deleted_at"])

    if not inspector.has_table("site_content"):
        op.create_table(
            "site_content",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("slug", sa.String(length=160), nullable=False),
            sa.Column("section", sa.String(length=30), nullable=False),
            sa.Column("content_type", sa.String(length=20), nullable=False, server_default="section"),
            sa.Column("title", sa.String(length=180), nullable=False),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("image_url", sa.String(length=1000), nullable=True),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_site_content_slug", "site_content", ["slug"], unique=True)
        op.create_index("ix_site_content_section", "site_content", ["section"])
        op.create_index("ix_site_content_is_published", "site_content", ["is_published"])
        op.create_index("ix_site_content_deleted_at", "site_content", ["deleted_at"])
        op.create_index("ix_site_content_section_order", "site_content", ["section", "sort_order"])


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("site_content"):
        op.drop_table("site_content")
    for table_name in ("members", "events"):
        if table_name in inspector.get_table_names() and "deleted_at" in {
            column["name"] for column in inspector.get_columns(table_name)
        }:
            op.drop_index(f"ix_{table_name}_deleted_at", table_name=table_name)
            op.drop_column(table_name, "deleted_at")