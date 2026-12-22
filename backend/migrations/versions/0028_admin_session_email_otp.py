"""Track email OTP completion on administrator sessions."""
import sqlalchemy as sa
from alembic import op


revision = "0028_admin_session_email_otp"
down_revision = "0027_admin_email_otp"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("admin_sessions"):
        return
    columns = {column["name"] for column in inspector.get_columns("admin_sessions")}
    if "email_otp_verified" not in columns:
        op.add_column(
            "admin_sessions",
            sa.Column("email_otp_verified", sa.Boolean(), server_default=sa.false(), nullable=False),
        )


def downgrade():
    # Keep the authentication gate intact during forward recovery.
    pass