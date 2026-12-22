import pytest

from backend.app.database import normalize_database_url


@pytest.mark.parametrize(
    ("database_url", "expected"),
    [
        ("postgres://user:password@database:5432/club", "postgresql+psycopg://user:password@database:5432/club"),
        ("postgresql://user:password@database:5432/club", "postgresql+psycopg://user:password@database:5432/club"),
        ("postgresql+psycopg://user:password@database:5432/club", "postgresql+psycopg://user:password@database:5432/club"),
        ("sqlite:///./ccrc_ebs.db", "sqlite:///./ccrc_ebs.db"),
    ],
)
def test_normalize_database_url_uses_installed_postgresql_driver(database_url, expected):
    assert normalize_database_url(database_url) == expected