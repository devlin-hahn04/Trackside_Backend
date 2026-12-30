import psycopg
import pytest
from psycopg.pq import TransactionStatus
from sqlalchemy.engine import make_url

from trackside import dao, db, handlers


def test_real_read_connection_characteristics_and_close(read_target):
    with db.read_connection() as connection:
        assert connection.autocommit
        assert connection.info.transaction_status == TransactionStatus.INTRANS
        row = connection.execute("""SELECT current_setting('transaction_isolation') AS isolation,
            current_setting('transaction_read_only') AS read_only,
            current_setting('statement_timeout') AS statement_timeout,
            current_setting('lock_timeout') AS lock_timeout, current_schema() AS schema""").fetchone()
        assert row == {"isolation": "repeatable read", "read_only": "on", "statement_timeout": "10s",
                       "lock_timeout": "3s", "schema": read_target[2]}
        assert connection.info.get_parameters()["connect_timeout"] == "5"
    assert connection.closed


def test_read_only_write_rejection_and_cleanup(read_target):
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        with db.read_connection() as connection:
            connection.execute("INSERT INTO season VALUES (2028)")
    assert connection.closed
    assert handlers.list_seasons()["data"] == [{"year": 2027}, {"year": 2026}]


def test_failed_query_rolls_back_before_reuse_and_closes(read_target):
    with db.read_connection() as connection:
        with pytest.raises(psycopg.errors.UndefinedColumn):
            with connection.transaction():
                connection.execute("SELECT nonexistent FROM season")
        assert connection.info.transaction_status == TransactionStatus.INTRANS
        assert connection.execute("SELECT count(*) AS count FROM season").fetchone() == {"count": 2}
    assert connection.closed


def test_handler_query_error_is_not_empty_success_and_closes(read_target, monkeypatch):
    seen = []

    def fail(connection, race_id):
        seen.append(connection)
        return connection.execute("SELECT nonexistent FROM season").fetchall()

    monkeypatch.setattr(dao, "wdc", fail)
    with pytest.raises(psycopg.errors.UndefinedColumn):
        handlers.get_wdc(2026)
    assert seen[0].closed
    assert handlers.get_wcc(2026)["status"] == "available"


def test_handler_success_and_not_found_close_connection(read_target, monkeypatch):
    seen = []
    original = dao.season

    def observe(connection, year):
        seen.append(connection)
        return original(connection, year)

    monkeypatch.setattr(dao, "season", observe)
    assert handlers.get_wdc(2026)["status"] == "available"
    assert seen[-1].closed
    with pytest.raises(handlers.ResourceNotFound):
        handlers.get_wdc(2025)
    assert seen[-1].closed


def test_connection_refused_propagates(read_target, monkeypatch):
    # Port 1 on the verified isolated test host cannot address development storage.
    from trackside.config import database_url

    url = database_url().set(port=1)
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    with pytest.raises(psycopg.OperationalError):
        handlers.get_wdc(2026)


def test_url_options_survive_and_deadlines_override_them(read_target, monkeypatch):
    import os

    url = make_url(os.environ["DATABASE_URL"])
    options = url.query["options"] + " -c statement_timeout=0 -c lock_timeout=0"
    monkeypatch.setenv("DATABASE_URL", url.update_query_dict({"options": options}).render_as_string(hide_password=False))
    with db.read_connection() as connection:
        assert connection.execute("SHOW statement_timeout").fetchone() == {"statement_timeout": "10s"}
        assert connection.execute("SHOW lock_timeout").fetchone() == {"lock_timeout": "3s"}
        assert dao.season(connection, 2026) == {"year": 2026}


def test_read_context_keeps_snapshot_across_independent_writer(read_target):
    connect, _, _ = read_target
    with db.read_connection() as reader, connect() as writer:
        before = dao.seasons(reader)
        writer.execute("INSERT INTO season VALUES (2028)")
        assert dao.seasons(reader) == before
    assert reader.closed
    with db.read_connection() as reader:
        assert dao.seasons(reader) == [{"year": 2028}] + before
