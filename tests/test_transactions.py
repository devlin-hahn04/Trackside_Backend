from decimal import Decimal

import psycopg
import pytest


def snapshot(connection):
    wdc = connection.execute("""SELECT driver_id, points, updated_at FROM driver_standings
        WHERE race_id=(SELECT race_id FROM race WHERE name='Example Sprint') ORDER BY driver_id""").fetchall()
    wcc = connection.execute("""SELECT constructor_id, points, updated_at FROM constructor_standings
        WHERE race_id=(SELECT race_id FROM race WHERE name='Example Sprint') ORDER BY constructor_id""").fetchall()
    metadata = connection.execute("""SELECT status, standings_stage, standings_updated_at
        FROM race WHERE name='Example Sprint'""").fetchone()
    return wdc, wcc, metadata


def test_failed_wcc_write_rolls_back_wdc_and_metadata(sandbox):
    connect, _, _ = sandbox
    with connect() as writer, connect() as observer:
        before = snapshot(observer)
        with pytest.raises(psycopg.errors.CheckViolation):
            with writer.transaction():
                writer.execute("SELECT race_id FROM race WHERE name='Example Sprint' FOR UPDATE")
                writer.execute("""UPDATE driver_standings SET points=points-1.00001, updated_at='2026-03-16Z'
                    WHERE race_id=(SELECT race_id FROM race WHERE name='Example Sprint')""")
                writer.execute("""UPDATE race SET status='completed', standings_stage='post_race',
                    standings_updated_at='2026-03-16Z' WHERE name='Example Sprint'""")
                assert snapshot(observer) == before
                writer.execute("""UPDATE constructor_standings SET position=0, updated_at='2026-03-16Z'
                    WHERE race_id=(SELECT race_id FROM race WHERE name='Example Sprint')""")
        assert snapshot(observer) == before
        assert snapshot(writer) == before


def test_complete_update_commits_atomically_with_repeatable_read(sandbox):
    connect, _, _ = sandbox
    with connect() as writer, connect() as observer, connect() as reader:
        before = snapshot(observer)
        with reader.transaction():
            reader.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            assert snapshot(reader) == before
            with writer.transaction():
                writer.execute("SELECT race_id FROM race WHERE name='Example Sprint' FOR UPDATE")
                writer.execute("""UPDATE driver_standings SET points=points-1.00001, updated_at='2026-03-16Z'
                    WHERE race_id=(SELECT race_id FROM race WHERE name='Example Sprint')""")
                assert snapshot(observer) == before
                writer.execute("""UPDATE constructor_standings SET points=points-2.00002, updated_at='2026-03-16Z'
                    WHERE race_id=(SELECT race_id FROM race WHERE name='Example Sprint')""")
                writer.execute("""UPDATE race SET status='completed', standings_stage='post_race',
                    standings_updated_at='2026-03-16Z' WHERE name='Example Sprint'""")
                assert snapshot(observer) == before
            after = snapshot(observer)
            assert [row[1] for row in after[0]] == [row[1] - Decimal("1.00001") for row in before[0]]
            assert [row[1] for row in after[1]] == [row[1] - Decimal("2.00002") for row in before[1]]
            assert all(new[2] > old[2] for group in (0, 1) for old, new in zip(before[group], after[group], strict=True))
            assert after[2][:2] == ("completed", "post_race")
            assert after[2][2] > before[2][2]
            assert snapshot(reader) == before
        assert snapshot(reader) == after


@pytest.mark.parametrize("operation,query", [("get_wdc", "wdc"), ("get_wcc", "wcc"),
                                             ("get_constructor_drivers", "constructor_drivers")])
def test_actual_handler_snapshot_during_publication(read_target, monkeypatch, operation, query):
    from trackside import dao, handlers

    connect, _, _ = read_target
    args = (2026, 2) if operation == "get_constructor_drivers" else (2026,)
    before = getattr(handlers, operation)(*args)
    original = getattr(dao, query)

    def publish_between_metadata_and_payload(connection, *query_args):
        with connect() as writer, writer.transaction():
            writer.execute("UPDATE driver_standings SET points=points-1.00001 WHERE race_id=3")
            writer.execute("UPDATE constructor_standings SET points=points-2.00002 WHERE race_id=3")
            writer.execute("UPDATE round_lineup SET driver_number=15 WHERE race_id=3 AND driver_id=1")
            writer.execute("""UPDATE race SET standings_stage='post_race', status='completed',
                standings_updated_at='2026-03-16Z', lineup_published_at='2026-03-16Z' WHERE race_id=3""")
        return original(connection, *query_args)

    monkeypatch.setattr(dao, query, publish_between_metadata_and_payload)
    assert getattr(handlers, operation)(*args) == before
    monkeypatch.setattr(dao, query, original)
    after = getattr(handlers, operation)(*args)
    assert after["publication"]["standings_stage"] == "post_race"
    assert after["publication"]["standings_updated_at"] > before["publication"]["standings_updated_at"]
    if operation == "get_constructor_drivers":
        assert after["data"][0]["driver_number"] == 15
    else:
        delta = Decimal("1.00001" if operation == "get_wdc" else "2.00002")
        assert after["data"][0]["points"] == before["data"][0]["points"] - delta
