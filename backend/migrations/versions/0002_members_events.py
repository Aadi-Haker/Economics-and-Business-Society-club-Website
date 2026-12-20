"""Add public member and event management.

Revision ID: 0002_members_events
Revises: 0001_initial
"""
from datetime import datetime, timezone

from alembic import op
from sqlalchemy import insert, select

from app.models import Event, Member


revision = "0002_members_events"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    for table in (Member.__table__, Event.__table__, Event.__table__.metadata.tables["event_registrations"]):
        table.create(bind=bind, checkfirst=True)

    members = Member.__table__
    if not bind.execute(select(members.c.id).limit(1)).first():
        bind.execute(
            insert(members),
            [
                {"slug": "adhya-giri", "full_name": "Adhya Giri", "position": "President", "photo_url": "assets/members/president.jpeg", "sort_order": 10, "social_links": {}},
                {"slug": "deepshika-giree", "full_name": "Deepshika Giree", "position": "Vice President", "photo_url": "assets/members/vice president(2).jpeg", "sort_order": 20, "social_links": {}},
                {"slug": "alisha-khadka", "full_name": "Alisha Khadka", "position": "Treasurer", "photo_url": "assets/members/treasure.jpeg", "sort_order": 30, "social_links": {}},
                {"slug": "bishowsan-shahi", "full_name": "Bishowsan Shahi", "position": "Club Executive Director", "photo_url": "assets/members/executive director.jpeg", "sort_order": 40, "social_links": {}},
                {"slug": "adarsha-pant", "full_name": "Adarsha Pant", "position": "Secretary", "photo_url": "assets/members/secretary.jpeg", "sort_order": 50, "social_links": {}},
                {"slug": "kishan-yadav", "full_name": "Kishan Yadav", "position": "Program Incharge", "photo_url": "assets/members/program incharge.jpeg", "sort_order": 60, "social_links": {}},
                {"slug": "aryan-jayswal", "full_name": "Aryan Jayswal", "position": "Coordinator", "photo_url": "assets/members/coordinator.jpeg", "sort_order": 70, "social_links": {}},
                {"slug": "yash-sharma", "full_name": "Yash Sharma", "position": "IT Head", "photo_url": "assets/members/it head.jpeg", "sort_order": 80, "social_links": {}},
                {"slug": "ashutosh-khatri", "full_name": "Ashutosh Khatri", "position": "IT Head", "photo_url": "assets/members/it head(2).jpeg", "sort_order": 90, "social_links": {}},
                {"slug": "rocky-jaiswal", "full_name": "Rocky Jaiswal", "position": "Content Creator", "photo_url": "assets/members/content creator(2).jpeg", "sort_order": 100, "social_links": {}},
                {"slug": "ankush-kr-singh", "full_name": "Ankush Kr. Singh", "position": "Communication Incharge", "photo_url": "assets/members/communication incharge.jpeg", "sort_order": 110, "social_links": {}},
            ],
        )

    events = Event.__table__
    if not bind.execute(select(events.c.id).limit(1)).first():
        bind.execute(
            insert(events),
            [
                {
                    "slug": "annual-community-blood-donation-health-camp",
                    "title": "Annual Community Blood Donation & Health Camp",
                    "description": "Join our medical volunteers and local hospital partners to donate blood and get free general health checkups.",
                    "starts_at": datetime(2027, 1, 18, 9, tzinfo=timezone.utc),
                    "time_label": "9:00 AM - 3:00 PM",
                    "location": "City Community Hall",
                    "image_url": "https://images.unsplash.com/photo-1615461066841-6116e61058f4?auto=format&fit=crop&w=800&q=80",
                    "registration_open": False,
                    "status": "published",
                },
                {
                    "slug": "youth-leadership-career-bootcamp",
                    "title": "Youth Leadership & Career Bootcamp",
                    "description": "Interactive workshops on public speaking, entrepreneurship, and digital skills led by industry mentors.",
                    "starts_at": datetime(2027, 2, 5, 10, 30, tzinfo=timezone.utc),
                    "time_label": "10:30 AM - 4:30 PM",
                    "location": "Innovation Hub Auditorium",
                    "image_url": "https://images.unsplash.com/photo-1515187029135-18ee286d815b?auto=format&fit=crop&w=800&q=80",
                    "registration_open": False,
                    "status": "published",
                },
                {
                    "slug": "green-city-tree-plantation-drive",
                    "title": "Green City Tree Plantation Drive",
                    "description": "Planting 500+ native saplings to expand urban green cover and promote environmental stewardship.",
                    "starts_at": datetime(2027, 3, 12, 7, 30, tzinfo=timezone.utc),
                    "time_label": "7:30 AM - 11:30 AM",
                    "location": "Riverside Park",
                    "image_url": "https://images.unsplash.com/photo-1542601906990-b4d3fb778b09?auto=format&fit=crop&w=800&q=80",
                    "registration_open": False,
                    "status": "published",
                },
                {
                    "slug": "winter-warmth-blanket-distribution",
                    "title": "Winter Warmth Blanket Distribution",
                    "description": "Successfully distributed 350 warm blankets and winter essentials to families in need.",
                    "starts_at": datetime(2026, 11, 22, 11, tzinfo=timezone.utc),
                    "time_label": "11:00 AM - 4:00 PM",
                    "location": "Old Town Shelter",
                    "image_url": "https://images.unsplash.com/photo-1488521787991-ed7bbaae773c?auto=format&fit=crop&w=800&q=80",
                    "registration_open": False,
                    "status": "published",
                },
            ],
        )


def downgrade():
    bind = op.get_bind()
    op.drop_table("event_registrations")
    op.drop_table("events")
    op.drop_table("members")
