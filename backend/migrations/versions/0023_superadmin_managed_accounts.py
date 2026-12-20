"""Support Super Administrator-managed User ID accounts.

Revision ID: 0023_superadmin_managed_accounts
Revises: 0022_administrator_audit_read
"""
import sqlalchemy as sa
from alembic import op


revision = "0023_superadmin_managed_accounts"
down_revision = "0022_administrator_audit_read"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("users"):
        return

    columns = {column["name"]: column for column in inspector.get_columns("users")}
    needs_name = "display_name" not in columns
    email_required = "email" in columns and not columns["email"]["nullable"]
    if needs_name or email_required:
        with op.batch_alter_table("users") as batch:
            if needs_name:
                batch.add_column(sa.Column("display_name", sa.String(length=120), nullable=True))
            if email_required:
                batch.alter_column("email", existing_type=sa.String(length=254), nullable=True)

    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("users")}
    if "login_id" in columns and "id" in columns:
        rows = bind.execute(sa.text("SELECT id, login_id FROM users ORDER BY id")).all()
        existing_ids = {str(login_id).casefold() for _, login_id in rows if login_id}
        for user_id, login_id in rows:
            if login_id:
                continue
            candidate = f"account{user_id}"
            suffix = 1
            while candidate.casefold() in existing_ids:
                candidate = f"account{user_id}{suffix}"
                suffix += 1
            bind.execute(
                sa.text("UPDATE users SET login_id = :login_id WHERE id = :user_id"),
                {"login_id": candidate, "user_id": user_id},
            )
            existing_ids.add(candidate.casefold())
    if inspector.has_table("roles"):
        bind.execute(sa.text("UPDATE roles SET label = 'Member' WHERE name = 'member'"))


def downgrade():
    # Keep account names, User IDs, nullable emails, and password state intact.
    pass