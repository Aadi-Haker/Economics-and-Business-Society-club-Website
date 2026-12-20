"""Update the executive director's member photo path.

Revision ID: 0013_update_executive_director_photo
Revises: 0012_remove_seeded_events
"""
from alembic import op
from sqlalchemy import text


revision = "0013_update_executive_director_photo"
down_revision = "0012_remove_seeded_events"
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
