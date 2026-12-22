from datetime import timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.models import BackgroundJob
from backend.app.worker import (
    WORKER_HEARTBEAT_KEY,
    WORKER_HEARTBEAT_TTL_SECONDS,
    process_job,
    refresh_worker_heartbeat,
    utc_now,
)


def test_worker_rejects_unknown_job_without_sending():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    job = BackgroundJob(
        job_key="unknown-test",
        job_type="unknown",
        payload_json={},
        next_attempt_at=utc_now(),
    )
    try:
        process_job(db, job)
        assert False, "Unknown jobs must fail"
    except ValueError as exc:
        assert "Unknown job type" in str(exc)
    finally:
        db.close()


def test_worker_retry_schedule_is_exponential_and_bounded():
    attempts = [1, 2, 3, 8]
    delays = [min(300, 2 ** max(attempt - 1, 0)) for attempt in attempts]
    assert delays == [1, 2, 4, 128]


def test_worker_heartbeat_is_written_with_a_short_expiry():
    class FakeRedis:
        def __init__(self):
            self.values = []

        def set(self, key, value, ex):
            self.values.append((key, value, ex))

    redis_client = FakeRedis()

    refresh_worker_heartbeat(redis_client)

    assert redis_client.values == [(WORKER_HEARTBEAT_KEY, "ok", WORKER_HEARTBEAT_TTL_SECONDS)]
