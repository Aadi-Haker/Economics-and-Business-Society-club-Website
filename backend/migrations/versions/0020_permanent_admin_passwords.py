"""Remove forced password-change flags from privileged accounts.

Revision ID: 0020_permanent_admin_passwords
Revises: 0019_must_change_password
"""
from alembic import op
import sqlalchemy as sa


revision = "0020_permanent_admin_passwords"
down_revision = "0019_must_change_password"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    user_columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    if "role" in user_columns:
        op.execute(sa.text("UPDATE users SET must_change_password = 0 WHERE role <> 'member'"))


def downgrade():
    # Password reset requirements are not restored: the prior flag state is
    # unavailable, and reintroducing forced resets would contradict the policy.
    pass