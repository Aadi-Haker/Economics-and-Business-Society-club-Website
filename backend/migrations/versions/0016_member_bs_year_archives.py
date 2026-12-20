"""Add BS-year scoped member archives.

Revision ID: 0016_member_bs_year_archives
Revises: 0015_custom_role_management
"""
from alembic import op
import sqlalchemy as sa


revision = "0016_member_bs_year_archives"
down_revision = "0015_custom_role_management"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("member_years"):
        op.create_table(
            "member_years",
            sa.Column("bs_year", sa.Integer(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint("bs_year BETWEEN 2000 AND 2200", name="ck_member_year_range"),
            sa.PrimaryKeyConstraint("bs_year"),
        )
    member_year_indexes = {index["name"] for index in sa.inspect(bind).get_indexes("member_years")}
    if "uq_member_years_single_active" not in member_year_indexes:
        op.create_index(
            "uq_member_years_single_active", "member_years", ["is_active"], unique=True,
            sqlite_where=sa.text("is_active = 1"), postgresql_where=sa.text("is_active"),
        )

    member_columns = {column["name"] for column in sa.inspect(bind).get_columns("members")}
    if "bs_year" not in member_columns:
        op.add_column("members", sa.Column("bs_year", sa.Integer(), nullable=False, server_default="2082"))
    member_indexes = {index["name"] for index in sa.inspect(bind).get_indexes("members")}
    if "ix_members_bs_year" not in member_indexes:
        op.create_index("ix_members_bs_year", "members", ["bs_year"])
    if "ix_members_bs_year_sort_order" not in member_indexes:
        op.create_index("ix_members_bs_year_sort_order", "members", ["bs_year", "sort_order"])

    active_year = bind.execute(sa.text("SELECT bs_year FROM member_years WHERE is_active = TRUE LIMIT 1")).scalar_one_or_none()
    if active_year is None:
        registered_2082 = bind.execute(sa.text("SELECT bs_year FROM member_years WHERE bs_year = 2082")).scalar_one_or_none()
        if registered_2082 is None:
            bind.execute(sa.text("INSERT INTO member_years (bs_year, is_active) VALUES (2082, TRUE)"))
        else:
            bind.execute(sa.text("UPDATE member_years SET is_active = TRUE WHERE bs_year = 2082"))


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("members"):
        member_indexes = {index["name"] for index in inspector.get_indexes("members")}
        if "ix_members_bs_year_sort_order" in member_indexes:
            op.drop_index("ix_members_bs_year_sort_order", table_name="members")
        if "ix_members_bs_year" in member_indexes:
            op.drop_index("ix_members_bs_year", table_name="members")
        if "bs_year" in {column["name"] for column in sa.inspect(bind).get_columns("members")}:
            with op.batch_alter_table("members") as batch_op:
                batch_op.drop_column("bs_year")
    if inspector.has_table("member_years"):
        member_year_indexes = {index["name"] for index in sa.inspect(bind).get_indexes("member_years")}
        if "uq_member_years_single_active" in member_year_indexes:
            op.drop_index("uq_member_years_single_active", table_name="member_years")
        op.drop_table("member_years")