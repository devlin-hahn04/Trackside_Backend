from decimal import Decimal

import psycopg
import pytest
from psycopg import sql


@pytest.mark.parametrize("table,column,value,constraint", [
    ("season", "year", 2013, "ck_season_modern_year"),
    ("race", "round_number", 0, "ck_race_round"),
    ("race", "round_number", -1, "ck_race_round"),
    ("race", "status", "finished", "ck_race_status"),
    ("race", "standings_stage", "unknown", "ck_race_standings_stage"),
    ("round_lineup", "driver_number", 0, "ck_lineup_number"),
    ("round_lineup", "driver_number", 100, "ck_lineup_number"),
    ("circuit", "latitude", "90.00001", "ck_circuit_latitude"),
    ("circuit", "latitude", "-90.00001", "ck_circuit_latitude"),
    ("circuit", "longitude", "180.00001", "ck_circuit_longitude"),
    ("circuit", "longitude", "-180.00001", "ck_circuit_longitude"),
    *[("circuit", column, value, "ck_circuit_" + column)
      for column in ("latitude", "longitude") for value in ("NaN", "Infinity", "-Infinity")],
    *[(table, "points", value, "ck_" + table + "_points")
      for table in ("driver_standings", "constructor_standings") for value in ("NaN", "Infinity", "-Infinity")],
    *[(table, "classification_status", "mystery", "ck_" + table + "_classification")
      for table in ("driver_standings", "constructor_standings")],
])
def test_independent_checks(db, table, column, value, constraint):
    with pytest.raises(psycopg.errors.CheckViolation) as error:
        with db.transaction():
            db.execute(sql.SQL("UPDATE {} SET {} = %s").format(sql.Identifier(table), sql.Identifier(column)), (value,))
    assert error.value.diag.constraint_name == constraint


@pytest.mark.parametrize("table", ["driver_standings", "constructor_standings"])
@pytest.mark.parametrize("status,position,valid", [
    ("ranked", None, False), ("ranked", 0, False), ("ranked", -1, False),
    ("ranked", 1, True), ("unranked", None, True), ("excluded", None, True),
    ("unranked", 1, False), ("excluded", 1, False),
])
def test_classification_position_contract(db, table, status, position, valid):
    statement = sql.SQL("UPDATE {} SET classification_status=%s, position=%s").format(sql.Identifier(table))
    if valid:
        db.execute(statement, (status, position))
    else:
        with pytest.raises(psycopg.errors.CheckViolation) as error:
            with db.transaction():
                db.execute(statement, (status, position))
        assert error.value.diag.constraint_name == "ck_" + table + "_position"


@pytest.mark.parametrize("assignments,constraint", [
    ("has_sprint=false, sprint_start='2026-01-01Z'", "ck_race_sprint_time"),
    ("standings_stage='pending', standings_updated_at='2026-01-01Z'", "ck_race_publication_time"),
    ("standings_stage='post_race', standings_updated_at=NULL", "ck_race_publication_time"),
    ("standings_stage='post_sprint', standings_updated_at=NULL, has_sprint=true", "ck_race_publication_time"),
    ("standings_stage='post_sprint', standings_updated_at='2026-01-01Z', has_sprint=false", "ck_race_post_sprint"),
])
def test_race_state_checks(db, assignments, constraint):
    with pytest.raises(psycopg.errors.CheckViolation) as error:
        with db.transaction():
            db.execute("UPDATE race SET " + assignments + " WHERE name='Example Upcoming'")
    assert error.value.diag.constraint_name == constraint


@pytest.mark.parametrize("table,column", [(table, column) for table, columns in [
    ("season", ["year"]),
    ("driver", ["driver_id", "driver_key", "name", "updated_at"]),
    ("season_constructor", ["constructor_id", "season_year", "constructor_key", "name", "updated_at"]),
    ("circuit", ["circuit_id", "circuit_key", "name", "country"]),
    ("race", ["race_id", "season_year", "circuit_id", "name", "has_sprint", "status", "standings_stage"]),
    ("round_lineup", ["race_id", "driver_id", "season_year", "constructor_id", "driver_number"]),
    ("driver_standings", ["race_id", "driver_id", "points", "classification_status", "updated_at"]),
    ("constructor_standings", ["race_id", "constructor_id", "season_year", "points", "classification_status", "updated_at"]),
] for column in columns])
def test_required_columns_cannot_be_null(db, table, column):
    identities = {"driver": "driver_id", "season_constructor": "constructor_id", "circuit": "circuit_id", "race": "race_id"}
    # Identity columns reject explicit updates before the NOT NULL check.
    expected = psycopg.errors.GeneratedAlways if identities.get(table) == column else psycopg.errors.NotNullViolation
    with pytest.raises(expected):
        with db.transaction():
            db.execute(sql.SQL("UPDATE {} SET {} = NULL").format(sql.Identifier(table), sql.Identifier(column)))


@pytest.mark.parametrize("table,columns,constraint", [
    ("season", "year", "pk_season"),
    ("driver", "driver_key, name", "uq_driver_key"),
    ("circuit", "circuit_key, name, country", "uq_circuit_key"),
    ("season_constructor", "season_year, constructor_key, name", "uq_constructor_season_key"),
    ("race", "season_year, circuit_id, round_number, name, has_sprint, status, standings_stage, standings_updated_at", "uq_race_season_round"),
    ("round_lineup", "race_id, driver_id, season_year, constructor_id, driver_number", "pk_round_lineup"),
    ("driver_standings", "race_id, driver_id, points, position, classification_status", "pk_driver_standings"),
    ("constructor_standings", "race_id, constructor_id, season_year, points, position, classification_status", "pk_constructor_standings"),
])
def test_duplicate_keys(db, table, columns, constraint):
    with pytest.raises(psycopg.errors.UniqueViolation) as error:
        with db.transaction():
            db.execute(sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {} LIMIT 1").format(
                sql.Identifier(table), sql.SQL(columns), sql.SQL(columns), sql.Identifier(table)))
    assert error.value.diag.constraint_name == constraint


def test_unique_racing_number_with_distinct_driver(db):
    with pytest.raises(psycopg.errors.UniqueViolation) as error:
        with db.transaction():
            db.execute("""INSERT INTO round_lineup (race_id, driver_id, season_year, constructor_id, driver_number)
                SELECT l.race_id, d.driver_id, l.season_year, l.constructor_id, l.driver_number
                FROM round_lineup l CROSS JOIN driver d JOIN race r ON r.race_id=l.race_id
                WHERE r.name='Example One' AND d.driver_key='fake-echo' LIMIT 1""")
    assert error.value.diag.constraint_name == "uq_lineup_race_number"


@pytest.mark.parametrize("table,prefix", [("round_lineup", "lineup"), ("constructor_standings", "constructor_standings")])
@pytest.mark.parametrize("parent", ["race", "constructor"])
def test_both_same_season_relationships(db, table, prefix, parent):
    # Change just the parent ID, retaining a valid but mismatched child season.
    column = "race_id" if parent == "race" else "constructor_id"
    target = "race" if parent == "race" else "season_constructor"
    predicate = "driver_id=(SELECT driver_id FROM driver WHERE driver_key='fake-dusk')" if table == "round_lineup" else "ctid=(SELECT ctid FROM constructor_standings WHERE season_year=2026 LIMIT 1)"
    with pytest.raises(psycopg.errors.ForeignKeyViolation) as error:
        with db.transaction():
            db.execute(sql.SQL("UPDATE {} SET {}=(SELECT {} FROM {} WHERE season_year=2027 LIMIT 1) WHERE " + predicate).format(
                sql.Identifier(table), sql.Identifier(column), sql.Identifier(column), sql.Identifier(target)))
    assert error.value.diag.constraint_name == "fk_" + prefix + "_" + parent + "_season"


@pytest.mark.parametrize("table", ["season", "driver", "season_constructor", "circuit", "race"])
def test_historical_parents_cannot_be_deleted(db, table):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with db.transaction():
            db.execute(sql.SQL("DELETE FROM {}").format(sql.Identifier(table)))


@pytest.mark.parametrize("statement,constraint", [
    ("INSERT INTO season_constructor (season_year,constructor_key,name) VALUES (-1,'missing','Missing')", "fk_constructor_season"),
    ("INSERT INTO race (season_year,circuit_id,name,has_sprint,status,standings_stage) SELECT -1,circuit_id,'Missing',false,'scheduled','pending' FROM circuit", "fk_race_season"),
    ("UPDATE race SET circuit_id=-1", "fk_race_circuit"),
    ("UPDATE round_lineup SET driver_id=-1 WHERE ctid=(SELECT ctid FROM round_lineup LIMIT 1)", "fk_lineup_driver"),
    ("UPDATE driver_standings SET driver_id=-1 WHERE ctid=(SELECT ctid FROM driver_standings LIMIT 1)", "fk_driver_standings_driver"),
    ("UPDATE driver_standings SET race_id=-1 WHERE ctid=(SELECT ctid FROM driver_standings LIMIT 1)", "fk_driver_standings_race"),
])
def test_missing_parent_rejected(db, statement, constraint):
    with pytest.raises(psycopg.errors.ForeignKeyViolation) as error:
        with db.transaction():
            db.execute(statement)
    assert error.value.diag.constraint_name == constraint


def test_optional_fields_and_bounds(db):
    db.execute("UPDATE driver SET photo_url=NULL")
    db.execute("UPDATE season_constructor SET logo_url=NULL")
    db.execute("UPDATE circuit SET city=NULL, latitude=-90, longitude=180")
    assert db.execute("SELECT latitude, longitude FROM circuit").fetchone() == (Decimal(-90), Decimal(180))
    db.execute("UPDATE circuit SET latitude=90, longitude=-180")
    db.execute("UPDATE circuit SET latitude=NULL, longitude=NULL")
    db.execute("""UPDATE race SET round_number=NULL, race_start=NULL, sprint_start=NULL,
        standings_stage='pending', standings_updated_at=NULL, lineup_published_at=NULL""")
    assert db.execute("SELECT count(*) FROM race WHERE round_number IS NULL").fetchone()[0] == 7


def test_round_renumbering_retains_identity_and_history(db):
    before = db.execute("SELECT race_id, round_number FROM race WHERE season_year=2026 AND round_number IN (1,2) ORDER BY race_id").fetchall()
    entries = db.execute("SELECT race_id, driver_id FROM round_lineup ORDER BY race_id, driver_id").fetchall()
    db.execute("UPDATE race SET round_number=NULL WHERE season_year=2026 AND round_number IN (1,2)")
    for race_id, round_number in before:
        db.execute("UPDATE race SET round_number=%s WHERE race_id=%s", (3 - round_number, race_id))
    assert db.execute("SELECT race_id, round_number FROM race WHERE season_year=2026 AND round_number IN (1,2) ORDER BY race_id").fetchall() == [(rid, 3 - rnd) for rid, rnd in before]
    assert db.execute("SELECT race_id, driver_id FROM round_lineup ORDER BY race_id, driver_id").fetchall() == entries


@pytest.mark.parametrize("table", ["driver_standings", "constructor_standings"])
def test_exact_points_lower_correction_and_explicit_updated_at(db, table):
    before = db.execute(sql.SQL("SELECT min(updated_at) FROM {}").format(sql.Identifier(table))).fetchone()[0]
    value = Decimal("-123.12345678901234567890123456789")
    db.execute(sql.SQL("UPDATE {} SET points=%s").format(sql.Identifier(table)), (value,))
    assert db.execute(sql.SQL("SELECT DISTINCT points, updated_at FROM {}").format(sql.Identifier(table))).fetchall() == [(value, before)]
    db.execute(sql.SQL("UPDATE {} SET updated_at='2026-04-01Z'").format(sql.Identifier(table)))
    assert db.execute(sql.SQL("SELECT min(updated_at) > %s FROM {}").format(sql.Identifier(table)), (before,)).fetchone()[0]


def test_fixture_relationships_and_current_photo(db):
    history = db.execute("""SELECT r.round_number, c.constructor_key, l.driver_number, d.photo_url
        FROM round_lineup l JOIN race r USING (race_id) JOIN driver d USING (driver_id)
        JOIN season_constructor c ON c.constructor_id=l.constructor_id
        WHERE d.driver_key='fake-aero' AND r.season_year=2026 ORDER BY r.round_number""").fetchall()
    assert history == [(1, "fake-red", 12, "https://example.invalid/latest-blue.png"),
                       (2, "fake-red", 13, "https://example.invalid/latest-blue.png"),
                       (3, "fake-blue", 14, "https://example.invalid/latest-blue.png")]
    assert db.execute("""SELECT r.round_number, d.driver_key FROM round_lineup l
        JOIN race r USING (race_id) JOIN driver d USING (driver_id)
        WHERE d.driver_key IN ('fake-birch','fake-cedar') ORDER BY r.round_number""").fetchall() == [
            (1, "fake-birch"), (2, "fake-cedar"), (3, "fake-birch")]
    rows = db.execute("""SELECT d.driver_key, s.position, s.points, l.driver_id IS NOT NULL
        FROM driver_standings s JOIN race r USING (race_id) JOIN driver d USING (driver_id)
        LEFT JOIN round_lineup l ON (l.race_id,l.driver_id)=(s.race_id,s.driver_id)
        WHERE r.name='Example Sprint' ORDER BY s.position NULLS LAST, d.driver_id""").fetchall()
    assert rows == [("fake-aero", 1, Decimal("100.125"), True),
                    ("fake-birch", 2, Decimal(110), True),
                    ("fake-cedar", 3, Decimal("1.5"), False),
                    ("fake-echo", 4, Decimal("1.00001"), False),
                    ("fake-dusk", None, Decimal("-0.125"), False)]
    assert db.execute("""SELECT count(*) FROM round_lineup l JOIN driver d USING (driver_id)
        JOIN race r USING (race_id) WHERE d.driver_key='fake-dusk' AND r.round_number=1""").fetchone()[0] == 1


def test_wcc_is_independent_of_current_driver_totals(db):
    actual = db.execute("""SELECT s.points, sum(w.points) FROM constructor_standings s
        JOIN race r USING (race_id) JOIN round_lineup l USING (race_id, constructor_id)
        JOIN driver_standings w ON (w.race_id,w.driver_id)=(l.race_id,l.driver_id)
        WHERE r.name='Example Sprint' GROUP BY s.constructor_id, s.points ORDER BY s.points DESC""").fetchall()
    assert actual == [(Decimal("60.375"), Decimal(110)), (Decimal("59.5"), Decimal("100.125"))]


def test_lineup_and_standings_publication_are_independent(db):
    db.execute("UPDATE race SET lineup_published_at=NULL WHERE name='Example Sprint'")
    db.execute("UPDATE race SET lineup_published_at='2026-03-20Z' WHERE name='Example Upcoming'")
    assert db.execute("""SELECT standings_stage, standings_updated_at IS NOT NULL, lineup_published_at IS NOT NULL
        FROM race WHERE name='Example Sprint'""").fetchone() == ("post_sprint", True, False)
    assert db.execute("""SELECT standings_stage, standings_updated_at IS NOT NULL, lineup_published_at IS NOT NULL
        FROM race WHERE name='Example Upcoming'""").fetchone() == ("pending", False, True)
