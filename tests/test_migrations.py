import socket
import sys
from unittest.mock import Mock

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from conftest import ROOT, checked_test_connection, migrate


@pytest.mark.parametrize("url", [
    "postgresql://trackside_dev:secret@dev-db:5432/trackside_dev",
    "postgresql://trackside_test:secret@dev-db:5432/trackside_test",
    "postgresql://trackside_dev:secret@test-db:5432/trackside_test",
    "postgresql://trackside_test:secret@test-db:5432/trackside_dev",
    "postgresql://trackside_test:secret@test-db:5433/trackside_test",
    "postgresql://trackside_test:secret@test-db:5432/trackside_test?host=dev-db",
    "postgresql+psycopg://trackside_test:secret@test-db:5432/trackside_test",
])
def test_unsafe_target_rejected_before_connect(monkeypatch, url):
    connect = Mock(side_effect=AssertionError("must not connect"))
    monkeypatch.setattr(psycopg, "connect", connect)
    with pytest.raises(ValueError, match="Refusing"):
        checked_test_connection(url)
    connect.assert_not_called()


@pytest.mark.parametrize("identity", [
    ("trackside_dev", "trackside_test", "trackside-isolated-test", 17, "127.0.0.1"),
    ("trackside_test", "trackside_dev", "trackside-isolated-test", 17, "127.0.0.1"),
    ("trackside_test", "trackside_test", "trackside-development", 17, "127.0.0.1"),
    ("trackside_test", "trackside_test", "trackside-isolated-test", 16, "127.0.0.1"),
    ("trackside_test", "trackside_test", "trackside-isolated-test", 17, "192.0.2.1"),
])
def test_server_mismatch_is_read_only_and_closed(monkeypatch, identity):
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = identity
    monkeypatch.setattr(psycopg, "connect", Mock(return_value=connection))
    monkeypatch.setattr(socket, "getaddrinfo", Mock(return_value=[(0, 0, 0, "", ("127.0.0.1", 5432))]))
    with pytest.raises(ValueError, match="identity"):
        checked_test_connection("postgresql://trackside_test:secret@test-db:5432/trackside_test")
    assert connection.execute.call_count == 1
    assert connection.execute.call_args.args[0].strip().startswith("SELECT")
    connection.close.assert_called_once()


def test_runtime_and_deadlines(db):
    assert sys.version_info[:2] == (3, 12)
    assert db.execute("SHOW server_version_num").fetchone()[0].startswith("17")
    assert db.execute("SHOW statement_timeout").fetchone()[0] == "10s"
    assert db.execute("SHOW lock_timeout").fetchone()[0] == "3s"
    assert db.info.get_parameters()["connect_timeout"] == "5"


def test_upgrade_rerun_and_isolated_downgrade(sandbox):
    connect, engine, _ = sandbox
    with engine.begin() as connection:
        migrate(connection)
    with connect() as observer:
        assert observer.execute("SELECT count(*) FROM driver").fetchone()[0] == 5
    config = Config(str(ROOT / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "base")
        assert connection.execute(text("SELECT to_regclass('driver')")).scalar() is None
        migrate(connection)
    with connect() as observer:
        tables = observer.execute("SELECT tablename FROM pg_tables WHERE schemaname = current_schema()").fetchall()
        assert {row[0] for row in tables} == {
            "alembic_version", "season", "driver", "season_constructor", "circuit", "race",
            "round_lineup", "driver_standings", "constructor_standings",
        }
        assert observer.execute("SELECT count(*) FROM driver").fetchone()[0] == 0


def test_failed_initial_migration_rolls_back_partial_schema(sandbox):
    connect, engine, _ = sandbox
    config = Config(str(ROOT / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "base")
        # A collision after the first three tables makes the real revision fail midway.
        connection.execute(text("CREATE TABLE circuit (marker INTEGER)"))

    with pytest.raises(ProgrammingError) as error:
        with engine.begin() as connection:
            migrate(connection)
    assert error.value.orig.sqlstate == "42P07"

    with connect() as observer:
        assert observer.execute("""SELECT to_regclass('season'), to_regclass('driver'),
            to_regclass('season_constructor'), to_regclass('race')""").fetchone() == (None, None, None, None)
        assert observer.execute("SELECT count(*) FROM alembic_version").fetchone()[0] == 0
        assert observer.execute("SELECT marker FROM circuit").fetchall() == []
