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
