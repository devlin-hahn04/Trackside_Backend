import os
import socket
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[1]
OPTIONS = "-c statement_timeout=10000 -c lock_timeout=3000"


def checked_test_connection(value):
    """No mutation is permitted until both configured and server identities agree."""
    url = make_url(value)
    if (
        url.drivername != "postgresql"
        or url.host != "test-db"
        or url.port != 5432
        or url.username != "trackside_test"
        or url.database != "trackside_test"
        or url.query
    ):
        raise ValueError("Refusing non-isolated test target")
    connection = psycopg.connect(value, autocommit=True, connect_timeout=5, options=OPTIONS)
    try:
        identity = connection.execute("""
            SELECT current_database(), current_user, current_setting('cluster_name'),
                   current_setting('server_version_num')::integer / 10000,
                   host(inet_server_addr())
        """).fetchone()
        addresses = {entry[4][0] for entry in socket.getaddrinfo("test-db", 5432)}
        if identity[:4] != ("trackside_test", "trackside_test", "trackside-isolated-test", 17) or identity[4] not in addresses:
            raise ValueError("Refusing mismatched test server identity")
        return connection
    except BaseException:
        connection.close()
        raise


def migrate(connection, target="head"):
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["connection"] = connection
    command.upgrade(config, target)


@pytest.fixture(scope="session")
def test_target():
    value = os.environ.get("TEST_DATABASE_URL")
    if not value:
        raise ValueError("TEST_DATABASE_URL is required; no development fallback")
    with checked_test_connection(value):
        pass
    return value


@pytest.fixture
def sandbox(test_target):
    schema = "test_" + uuid4().hex
    # Every mutation, including teardown, uses a freshly verified test connection.
    with checked_test_connection(test_target) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    options = OPTIONS + " -c search_path=" + schema
    engine = create_engine(
        make_url(test_target).set(drivername="postgresql+psycopg"),
        poolclass=NullPool,
        connect_args={"connect_timeout": 5, "options": options},
    )

    def connect():
        connection = checked_test_connection(test_target)
        connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
        return connection

    try:
        with engine.begin() as connection:
            migrate(connection)
        with connect() as connection:
            connection.execute((ROOT / "tests/fixtures/synthetic.sql").read_text(), prepare=False)
        yield connect, engine, schema
    finally:
        engine.dispose()
        with checked_test_connection(test_target) as admin:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture
def db(sandbox):
    connect, _, _ = sandbox
    with connect() as connection:
        with connection.transaction(force_rollback=True):
            yield connection


@pytest.fixture
def read_target(sandbox, test_target, monkeypatch):
    """Route real application connections into the already verified seeded schema."""
    _, _, schema = sandbox
    url = make_url(test_target).update_query_dict({"options": "-c search_path=" + schema})
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    return sandbox
