"""Required database configuration for migrations and reads; no INI interpolation."""

import os

from sqlalchemy.engine import URL, make_url


def database_url() -> URL:
    value = os.environ.get("DATABASE_URL")
    if not value:
        raise ValueError("DATABASE_URL is required for explicit migrations and reads")
    url = make_url(value)
    if url.drivername not in {"postgresql", "postgresql+psycopg"}:
        raise ValueError("DATABASE_URL must use PostgreSQL with Psycopg 3")
    return url.set(drivername="postgresql+psycopg")
