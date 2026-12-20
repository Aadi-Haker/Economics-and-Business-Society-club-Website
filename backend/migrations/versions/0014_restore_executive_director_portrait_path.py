"""Restore the executive director's existing portrait path.

Revision ID: 0014_restore_executive_director_portrait_path
Revises: 0013_update_executive_director_photo
"""
from alembic import op
from sqlalchemy import text


revision = "0014_restore_executive_director_portrait_path"
down_revision = "0013_update_executive_director_photo"
branch_labels = None
depends_on = None


def upgrade():
    op.get_bind().execute(
        text("UPDATE members SET photo_url = :new WHERE slug = :slug"),
        {"new": "assets/members/executive director.jpeg", "slug": "bishowsan-shahi"},
    )


def downgrade():
    op.get_bind().execute(
        text("UPDATE members SET photo_url = :old WHERE slug = :slug AND photo_url = :new"),
        {
            "old": "assets/members/executive_director.jpeg",
            "new": "assets/members/executive director.jpeg",
            "slug": "bishowsan-shahi",
        },
    )
