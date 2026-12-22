"""Add notification inbox fields, support tickets, background jobs, and audit chaining."""
import sqlalchemy as sa
from alembic import op
import hashlib
import json


revision = "0026_security_modules"
down_revision = "0025_administrator_mfa"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)


    notif = "notifications"
    if inspector.has_table(notif):
        cols = {c["name"] for c in sa.inspect(bind).get_columns(notif)}
        if "recipient_user_id" not in cols:
            op.add_column(notif, sa.Column("recipient_user_id", sa.Integer(), nullable=True))
            op.create_index("ix_notifications_recipient_user_id", notif, ["recipient_user_id"])
        for name, typ in (
            ("title", sa.String(180)),
            ("body", sa.Text()),
        ):
            if name not in cols:
                op.add_column(notif, sa.Column(name, typ, nullable=True))
        cols = {c["name"] for c in sa.inspect(bind).get_columns(notif)}
        if "read_at" not in cols:
            op.add_column(notif, sa.Column("read_at", sa.DateTime(timezone=True), nullable=True))
            op.create_index("ix_notifications_read_at", notif, ["read_at"])

    audit = "activity_logs"
    if inspector.has_table(audit):
        cols = {c["name"] for c in sa.inspect(bind).get_columns(audit)}
        if "prev_hash" not in cols:
            op.add_column(audit, sa.Column("prev_hash", sa.String(64), nullable=True))
            op.create_index("ix_activity_logs_prev_hash", audit, ["prev_hash"])
        cols = {c["name"] for c in sa.inspect(bind).get_columns(audit)}
        if "entry_hash" not in cols:
            op.add_column(audit, sa.Column("entry_hash", sa.String(64), nullable=True))
            op.create_index("ix_activity_logs_entry_hash", audit, ["entry_hash"])

    if inspector.has_table("activity_logs"):
        rows = bind.execute(sa.text(
            "SELECT id, user_id, action, entity_type, entity_reference, metadata_json, created_at "
            "FROM activity_logs ORDER BY id"
        )).mappings().all()
        previous = ""
        for row in rows:
            metadata = row["metadata_json"]
            if isinstance(metadata, str):
                try:
                    metadata = json.loads(metadata)
                except json.JSONDecodeError:
                    metadata = {}
            created_at = row["created_at"]
            if hasattr(created_at, "isoformat"):
                if getattr(created_at, "tzinfo", None) is None:
                    created_at = created_at.replace(tzinfo=__import__("datetime").timezone.utc)
                created_at_text = created_at.astimezone(__import__("datetime").timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
            else:
                created_at_text = str(created_at)
            payload = {
                "prev": previous,
                "user_id": row["user_id"],
                "action": row["action"],
                "entity_type": row["entity_type"],
                "entity_reference": row["entity_reference"],
                "metadata": metadata or {},
                "created_at": created_at_text,
            }
            entry_hash = hashlib.sha256(
                json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            ).hexdigest()
            bind.execute(
                sa.text("UPDATE activity_logs SET prev_hash=:prev, entry_hash=:entry WHERE id=:id"),
                {"prev": previous or None, "entry": entry_hash, "id": row["id"]},
            )
            previous = entry_hash

    inspector = sa.inspect(bind)
    if not inspector.has_table("support_tickets"):
        op.create_table(
            "support_tickets",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("reference_id", sa.String(40), nullable=False),
            sa.Column("owner_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("owner_email", sa.String(254), nullable=True),
            sa.Column("subject", sa.String(180), nullable=False),
            sa.Column("category", sa.String(80), nullable=False),
            sa.Column("priority", sa.String(20), nullable=False, server_default="normal"),
            sa.Column("status", sa.String(20), nullable=False, server_default="open"),
            sa.Column("assigned_to", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint("priority IN ('low', 'normal', 'high', 'urgent')", name="ck_support_ticket_priority"),
            sa.CheckConstraint("status IN ('open', 'in_progress', 'waiting', 'resolved', 'closed')", name="ck_support_ticket_status"),
            sa.UniqueConstraint("reference_id", name="uq_support_tickets_reference_id"),
        )
        op.create_index("ix_support_tickets_owner_status", "support_tickets", ["owner_user_id", "status"])
        op.create_index("ix_support_tickets_owner_user_id", "support_tickets", ["owner_user_id"])
        op.create_index("ix_support_tickets_assigned_to", "support_tickets", ["assigned_to"])
        op.create_index("ix_support_tickets_owner_email", "support_tickets", ["owner_email"])
        op.create_index("ix_support_tickets_category", "support_tickets", ["category"])
        op.create_index("ix_support_tickets_priority", "support_tickets", ["priority"])
        op.create_index("ix_support_tickets_status", "support_tickets", ["status"])

    inspector = sa.inspect(bind)
    if not inspector.has_table("support_ticket_messages"):
        op.create_table(
            "support_ticket_messages",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False),
            sa.Column("author_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("is_internal", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_support_ticket_messages_ticket_id", "support_ticket_messages", ["ticket_id"])
        op.create_index("ix_support_ticket_messages_author_user_id", "support_ticket_messages", ["author_user_id"])
        op.create_index("ix_support_ticket_messages_ticket_created", "support_ticket_messages", ["ticket_id", "created_at"])

    inspector = sa.inspect(bind)
    if not inspector.has_table("background_jobs"):
        op.create_table(
            "background_jobs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("job_key", sa.String(80), nullable=False),
            sa.Column("job_type", sa.String(80), nullable=False),
            sa.Column("payload_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
            sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
            sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_error", sa.String(1000), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint("status IN ('queued', 'running', 'succeeded', 'failed', 'dead_letter')", name="ck_background_job_status"),
            sa.UniqueConstraint("job_key", name="uq_background_jobs_job_key"),
        )
        op.create_index("ix_background_jobs_job_key", "background_jobs", ["job_key"])
        op.create_index("ix_background_jobs_job_type", "background_jobs", ["job_type"])
        op.create_index("ix_background_jobs_status", "background_jobs", ["status"])
        op.create_index("ix_background_jobs_next_attempt_at", "background_jobs", ["next_attempt_at"])
        op.create_index("ix_background_jobs_status_next_attempt", "background_jobs", ["status", "next_attempt_at"])


def downgrade():
    # Preserve security and operational records; downgrade is forward-safe.
    pass
