"""Short-lived synchronous read snapshots; callers own the context scope."""

from contextlib import contextmanager
from urllib.parse import quote, urlencode

import psycopg
from psycopg.rows import dict_row

from trackside.config import database_url


@contextmanager
def read_connection():
    url = database_url().set(drivername="postgresql")
    dsn = url.set(query={}).render_as_string(hide_password=False)
    if url.query:
        # libpq URLs require percent-encoded spaces, not form-encoded plus signs.
        dsn += "?" + urlencode(url.query, doseq=True, quote_via=quote)
    with psycopg.connect(
        dsn,
        autocommit=True,
        connect_timeout=5,
        row_factory=dict_row,
    ) as connection:
        connection.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        connection.read_only = True
        connection.execute("SET statement_timeout = '10s'")
        connection.execute("SET lock_timeout = '3s'")
        with connection.transaction():
            yield connection
