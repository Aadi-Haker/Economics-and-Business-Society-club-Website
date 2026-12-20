"""Add gallery and announcement content management.

Revision ID: 0003_gallery_announcements
Revises: 0002_members_events
"""
from alembic import op
from sqlalchemy import insert, select

from app.models import Announcement, GalleryCategory, GalleryItem


revision = "0003_gallery_announcements"
down_revision = "0002_members_events"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    for table in (Announcement.__table__, GalleryCategory.__table__, GalleryItem.__table__):
        table.create(bind=bind, checkfirst=True)

    categories = GalleryCategory.__table__
    category = bind.execute(select(categories.c.id).where(categories.c.slug == "club-moments")).first()
    if not category:
        category_id = bind.execute(
            insert(categories).values(slug="club-moments", name="Club moments").returning(categories.c.id)
        ).scalar_one()
    else:
        category_id = category[0]

    items = GalleryItem.__table__
    if not bind.execute(select(items.c.id).limit(1)).first():
        bind.execute(
            insert(items).values(
                slug="ccrc-ebs-members",
                media_type="photo",
                title="CCRC Economics and Business Society members",
                description="A photograph of the CCRC Economics and Business Society community.",
                media_url="assets/group.jpeg",
                category_id=category_id,
                is_featured=True,
                is_published=True,
            )
        )


def downgrade():
    bind = op.get_bind()
    op.drop_table("gallery_items")
    op.drop_table("gallery_categories")
    op.drop_table("announcements")