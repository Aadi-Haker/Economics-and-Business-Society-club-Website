import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker


def normalize_database_url(database_url: str) -> str:
    if database_url.startswith("postgres://"):
        return "postgresql+psycopg://" + database_url.removeprefix("postgres://")
    if database_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + database_url.removeprefix("postgresql://")
    return database_url


DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL", "sqlite:///./ccrc_ebs.db"))


def _pool_setting(name, default, minimum, maximum):
    value = os.getenv(name, str(default))
    try:
        parsed = int(value)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer between {minimum} and {maximum}") from exc
    if not minimum <= parsed <= maximum:
        raise RuntimeError(f"{name} must be an integer between {minimum} and {maximum}")
    return parsed


connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {
    "connect_timeout": _pool_setting("DB_CONNECT_TIMEOUT_SECONDS", 5, 1, 60),
}
engine_options = {"pool_pre_ping": True, "connect_args": connect_args}
if not DATABASE_URL.startswith("sqlite"):
    engine_options.update(
        pool_size=_pool_setting("DB_POOL_SIZE", 5, 1, 100),
        max_overflow=_pool_setting("DB_MAX_OVERFLOW", 5, 0, 100),
        pool_timeout=_pool_setting("DB_POOL_TIMEOUT_SECONDS", 10, 1, 120),
        pool_recycle=_pool_setting("DB_POOL_RECYCLE_SECONDS", 1800, 60, 86400),
    )
engine = create_engine(DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()