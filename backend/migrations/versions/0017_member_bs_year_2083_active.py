"""Make BS 2083 the active member year.

Revision ID: 0017_member_bs_year_2083_active
Revises: 0016_member_bs_year_archives
"""
from alembic import op
import sqlalchemy as sa


revision = "0017_member_bs_year_2083_active"
down_revision = "0016_member_bs_year_archives"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("members") as batch_op:
            batch_op.alter_column(
                "bs_year", existing_type=sa.Integer(), existing_nullable=False, server_default="2083"
            )
    else:
        op.alter_column(
            "members", "bs_year", existing_type=sa.Integer(), existing_nullable=False, server_default="2083"
        )
    member_years = sa.table(
        "member_years",
        sa.column("bs_year", sa.Integer()),
        sa.column("is_active", sa.Boolean()),
    )
    bind.execute(sa.update(member_years).values(is_active=False))
    year_2083_exists = bind.execute(
        sa.select(member_years.c.bs_year).where(member_years.c.bs_year == 2083)
    ).scalar_one_or_none()
    if year_2083_exists is None:
        bind.execute(member_years.insert().values(bs_year=2083, is_active=False))
    bind.execute(
        sa.update(member_years).where(member_years.c.bs_year == 2083).values(is_active=True)
    )


def downgrade():
    bind = op.get_bind()
    member_years = sa.table(
        "member_years",
        sa.column("bs_year", sa.Integer()),
        sa.column("is_active", sa.Boolean()),
    )
    bind.execute(sa.update(member_years).values(is_active=False))
    bind.execute(
        sa.update(member_years).where(member_years.c.bs_year == 2082).values(is_active=True)
    )
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("members") as batch_op:
            batch_op.alter_column(
                "bs_year", existing_type=sa.Integer(), existing_nullable=False, server_default="2082"
            )
    else:
        op.alter_column(
            "members", "bs_year", existing_type=sa.Integer(), existing_nullable=False, server_default="2082"
        )