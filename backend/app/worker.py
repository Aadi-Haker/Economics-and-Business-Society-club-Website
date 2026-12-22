import logging
import os
import time
from datetime import timedelta

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select

from .database import SessionLocal
from .email_service import send_email
from .models import BackgroundJob


WORKER_HEARTBEAT_KEY = "ccrc:background-worker:heartbeat"
WORKER_HEARTBEAT_TTL_SECONDS = 30
logger = logging.getLogger(__name__)


def utc_now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)


def process_job(db, job: BackgroundJob) -> None:
    if job.job_type == "send_email":
        payload = job.payload_json or {}
        recipient = payload.get("recipient")
        subject = payload.get("subject")
        html_body = payload.get("html_body")
        text_body = payload.get("text_body")
        if not recipient:
            raise ValueError("Email recipient is required")
        if not subject or not html_body:
            raise ValueError("Email subject and HTML body are required")
        if not send_email(recipient, subject, html_body, text_body):
            raise RuntimeError("Email delivery failed")
        return
    raise ValueError(f"Unknown job type: {job.job_type}")


def refresh_worker_heartbeat(redis_client) -> None:
    if redis_client is None:
        return
    try:
        redis_client.set(WORKER_HEARTBEAT_KEY, "ok", ex=WORKER_HEARTBEAT_TTL_SECONDS)
    except RedisError:
        logger.warning("Background worker heartbeat could not be refreshed")


def run_worker(poll_seconds: float = 2.0) -> None:
    redis_url = os.getenv("REDIS_URL", "").strip()
    redis_client = Redis.from_url(
        redis_url,
        socket_connect_timeout=1,
        socket_timeout=1,
        decode_responses=True,
    ) if redis_url else None
    while True:
        refresh_worker_heartbeat(redis_client)
        db = SessionLocal()
        try:
            now = utc_now()
            job = db.execute(
                select(BackgroundJob)
                .where(BackgroundJob.status == "queued")
                .where(BackgroundJob.next_attempt_at <= now)
                .order_by(BackgroundJob.next_attempt_at.asc(), BackgroundJob.id.asc())
                .limit(1)
            ).scalar_one_or_none()
            if job:
                job.status = "running"
                job.started_at = now
                job.attempts += 1
                db.commit()
                try:
                    process_job(db, job)
                    job.status = "succeeded"
                    job.completed_at = utc_now()
                    job.last_error = None
                    db.commit()
                except Exception as exc:
                    db.rollback()
                    job = db.get(BackgroundJob, job.id)
                    if job is None:
                        continue
                    job.last_error = str(exc)[:1000]
                    if job.attempts >= job.max_attempts:
                        job.status = "dead_letter"
                    else:
                        job.status = "queued"
                        delay = min(300, 2 ** max(job.attempts - 1, 0))
                        job.next_attempt_at = utc_now() + timedelta(seconds=delay)
                    db.commit()
        finally:
            db.close()
        time.sleep(poll_seconds)


if __name__ == "__main__":
    run_worker()
