from decimal import Decimal

import pytest

from trackside import dao, db as database, handlers as h


@pytest.fixture
def writer(read_target):
    connect, _, _ = read_target
    with connect() as connection:
        yield connection


def by_key(rows, key):
    return next(row for row in rows if row["driver_key"] == key)


def test_selection_and_native_envelope(writer):
    writer.execute("UPDATE race SET standings_updated_at='2030-01-01Z' WHERE round_number=1 AND season_year=2026")
    assert h.list_seasons()["data"] == [{"year": 2027}, {"year": 2026}]
    result = h.get_wdc(2026)
    assert set(result) == {"status", "selection", "publication", "data"}
    assert result["status"] == "available"
    assert result["selection"] == {"season": 2026, "round": 3, "race_id": 3}
    assert result["publication"]["standings_stage"] == "post_sprint"
    assert result["publication"]["standings_updated_at"].utcoffset().total_seconds() == 0
    assert set(result["publication"]) == {"standings_stage", "standings_updated_at", "lineup_published_at"}
    assert h.get_wcc(2026)["selection"] == result["selection"]
    assert h.get_wdc(2026, 1)["selection"]["round"] == 1
    writer.execute("UPDATE race SET round_number=NULL WHERE race_id=3")
    assert h.get_wdc(2026)["selection"]["round"] == 2


@pytest.mark.parametrize("operation", [h.get_wdc, h.get_wcc])
def test_pending_children_and_preseason(writer, operation):
    writer.execute("""INSERT INTO driver_standings SELECT 4, driver_id, points, position,
        classification_status, updated_at FROM driver_standings WHERE race_id=3""")
    writer.execute("""INSERT INTO constructor_standings SELECT 4, constructor_id, season_year,
        points, position, classification_status, updated_at FROM constructor_standings WHERE race_id=3""")
    result = operation(2026, 4)
    assert result["status"] == "not_published" and result["data"] == []
    assert result["selection"] == {"season": 2026, "round": 4, "race_id": 4}
    with database.read_connection() as connection:
        assert dao.wdc(connection, 4) == []
        assert dao.wcc(connection, 4) == []
    result = operation(2027)
    assert result == {"status": "not_published", "selection": {"season": 2027, "round": None, "race_id": None},
                      "publication": {"standings_stage": None, "standings_updated_at": None,
                                      "lineup_published_at": None}, "data": []}
    assert operation(2027, 1)["publication"]["standings_stage"] == "pending"


@pytest.mark.parametrize("operation,args,resource", [
    (h.get_wdc, (2025,), "season"), (h.get_wcc, (2026, 99), "round"),
    (h.get_calendar, (2025,), "season"), (h.get_next_race, (2025,), "season"),
    (h.list_drivers, (2025,), "season"), (h.list_constructors, (2025,), "season"),
    (h.get_constructor_drivers, (2026, 3), "constructor"),
    (h.get_constructor_drivers, (2026, 999), "constructor"),
    (h.get_driver_entries, (2026, 999), "driver"),
])
def test_missing_resources(writer, operation, args, resource):
    with pytest.raises(h.ResourceNotFound) as error:
        operation(*args)
    assert error.value.resource == resource
    assert error.value.code == resource + "_not_found"
    assert isinstance(error.value, LookupError)


@pytest.mark.parametrize("value", [None, True, 2013, -1, 0, 2026.0, "2026", "2026; DROP TABLE season", 32768, 2**40])
def test_malformed_season(writer, value):
    for operation in (h.get_wdc, h.get_wcc, h.list_drivers, h.list_constructors, h.get_calendar, h.get_next_race):
        with pytest.raises(ValueError):
            operation(value)


@pytest.mark.parametrize("value", [True, 0, -1, "1 OR 1=1", 1.2, 2**40])
def test_malformed_round_and_id(writer, value):
    for operation in (h.get_wdc, h.get_wcc):
        with pytest.raises(ValueError):
            operation(2026, value)
    with pytest.raises(ValueError):
        h.get_constructor_drivers(2026, 1, value)
    with pytest.raises(ValueError):
        h.get_constructor_drivers(2026, value)
    with pytest.raises(ValueError):
        h.get_driver_entries(2026, value)


def test_selection_and_identity_integer_boundaries(writer):
    writer.execute("INSERT INTO season VALUES (2014), (32767)")
    assert h.get_calendar(2014)["data"] == []
    assert h.get_calendar(32767)["data"] == []
    writer.execute("UPDATE race SET round_number=32767 WHERE race_id=4")
    assert h.get_wdc(2026, 32767)["selection"]["race_id"] == 4
    for operation, args in ((h.get_wdc, (2026, 32768)), (h.get_wcc, (2026, 32768)),
                            (h.get_constructor_drivers, (2026, 1, 32768))):
        with pytest.raises(ValueError):
            operation(*args)
    for identity in (32768, 2147483647):
        for operation in (h.get_constructor_drivers, h.get_driver_entries):
            with pytest.raises(h.ResourceNotFound):
                operation(2026, identity)
    for operation in (h.get_constructor_drivers, h.get_driver_entries):
        with pytest.raises(ValueError):
            operation(2026, 2147483648)


def test_wdc_official_order_inactive_sprint_and_display(writer):
    rows = h.get_wdc(2026)["data"]
    assert [row["driver_key"] for row in rows] == ["fake-aero", "fake-birch", "fake-cedar", "fake-echo", "fake-dusk"]
    assert rows[0]["points"] == Decimal("100.125") < rows[1]["points"]
    assert set(rows[0]) == {"driver_id", "driver_key", "name", "photo_url", "points", "position",
                            "classification_status", "entry_status", "represented_number", "represented_team",
                            "display_team", "display_number", "display_source"}
    assert rows[0]["display_team"] == rows[0]["represented_team"] == {
        "constructor_id": 2, "constructor_key": "fake-blue", "name": "Example Blue 2026",
        "logo_url": "https://example.invalid/blue.png"}
    assert rows[0]["display_source"] == "current_entry"
    assert rows[0]["display_number"] == rows[0]["represented_number"] == 14
    dusk = by_key(rows, "fake-dusk")
    assert dusk["classification_status"] == "excluded" and dusk["position"] is None
    assert dusk["points"] == Decimal("-0.125")
    assert dusk["entry_status"] == "not_entered" and dusk["represented_team"] is None
    assert dusk["represented_number"] is None
    assert dusk["display_team"]["constructor_key"] == "fake-red"
    assert dusk["display_number"] == 44 and dusk["display_source"] == "previous_entry_this_season"
    echo = by_key(rows, "fake-echo")
    assert echo["points"] == Decimal("1.00001") and echo["entry_status"] == "not_entered"
    assert echo["display_team"] is echo["display_number"] is echo["display_source"] is None
    historical = h.get_wdc(2026, 1)["data"]
    assert historical[0]["represented_team"]["name"] == "Example Red 2026"
    assert historical[0]["represented_team"]["logo_url"] is None
    assert historical[0]["photo_url"] == "https://example.invalid/latest-blue.png"
    assert by_key(historical, "fake-dusk")["entry_status"] == "entered"  # DNS is still an entry.
    assert by_key(historical, "fake-dusk")["classification_status"] == "unranked"
    assert by_key(historical, "fake-birch")["photo_url"] is None


def test_unranked_stable_identity_order(writer):
    writer.execute("UPDATE driver_standings SET position=NULL, classification_status='unranked' WHERE race_id=3 AND driver_id IN (4,5)")
    assert [row["driver_id"] for row in h.get_wdc(2026)["data"]][-2:] == [4, 5]
    writer.execute("UPDATE constructor_standings SET position=NULL, classification_status='excluded' WHERE race_id=3")
    assert [row["constructor_id"] for row in h.get_wcc(2026)["data"]] == [1, 2]


def test_unknown_current_lineup_hides_raw_entry_and_uses_earlier(writer):
    writer.execute("UPDATE race SET lineup_published_at=NULL WHERE race_id=3")
    aero = h.get_wdc(2026)["data"][0]
    assert aero["entry_status"] == "unknown"
    assert aero["represented_team"] is aero["represented_number"] is None
    assert aero["display_team"]["constructor_key"] == "fake-red"
    assert aero["display_number"] == 13 and aero["display_source"] == "previous_entry_this_season"
    assert h.get_constructor_drivers(2026, 2)["data"] == []
    assert h.get_constructor_drivers(2026, 2)["status"] == "not_published"


def test_fallback_excludes_unpublished_future_other_season_and_unassigned(writer):
    writer.execute("UPDATE race SET lineup_published_at=NULL WHERE race_id=2")
    writer.execute("""INSERT INTO round_lineup VALUES
        (2,4,2026,2,45), (4,4,2026,2,46), (5,4,2026,2,47), (7,4,2027,3,48),
        (4,5,2026,2,49), (5,5,2026,2,50), (7,5,2027,3,51)""")
    writer.execute("UPDATE race SET lineup_published_at='2026-03-20Z' WHERE race_id IN (4,5,7)")
    rows = h.get_wdc(2026)["data"]
    assert by_key(rows, "fake-dusk")["display_number"] == 44
    assert by_key(rows, "fake-echo")["display_team"] is None
    writer.execute("UPDATE race SET lineup_published_at=NULL WHERE race_id=1")
    assert by_key(h.get_wdc(2026)["data"], "fake-dusk")["display_team"] is None
    writer.execute("UPDATE race SET round_number=NULL, lineup_published_at=NULL WHERE race_id=3")
    with database.read_connection() as connection:
        rows = dao.wdc(connection, 3)
    assert all(row["previous_id"] is None for row in rows)


def test_wcc_independent_exact_corrected_totals(writer):
    before = h.get_wcc(2026)
    assert [row["points"] for row in before["data"]] == [Decimal("60.375"), Decimal("59.5")]
    writer.execute("UPDATE constructor_standings SET points=-0.123456789123456789 WHERE race_id=3 AND constructor_id=1")
    writer.execute("UPDATE driver_standings SET points=999999 WHERE race_id=3")
    after = h.get_wcc(2026)
    assert after["data"][0]["points"] == Decimal("-0.123456789123456789")
    assert [row["constructor_id"] for row in after["data"]] == [1, 2]
    assert set(after["data"][0]) == {"constructor_id", "constructor_key", "name", "logo_url",
                                      "points", "position", "classification_status"}
    assert after["data"][0]["name"] == "Example Red 2026"
    assert h.list_constructors(2027)["data"] == [
        {"constructor_id": 3, "constructor_key": "fake-red", "name": "Example Red 2027", "logo_url": None}]


def test_constructor_default_explicit_and_empty_lineups(writer):
    writer.execute("UPDATE race SET lineup_published_at='2026-03-20Z' WHERE race_id IN (4,7)")
    writer.execute("INSERT INTO round_lineup VALUES (4,1,2026,1,15)")
    assert h.get_constructor_drivers(2026, 1)["selection"]["round"] == 3
    assert [d["driver_key"] for d in h.get_constructor_drivers(2026, 1)["data"]] == ["fake-birch"]
    explicit = h.get_constructor_drivers(2026, 1, 4)
    assert explicit["status"] == "available" and explicit["publication"]["standings_stage"] == "pending"
    assert explicit["data"][0]["driver_number"] == 15
    assert h.get_constructor_drivers(2026, 2, 4)["data"] == []
    assert h.get_constructor_drivers(2026, 2, 4)["status"] == "available"
    assert h.get_constructor_drivers(2027, 3)["status"] == "not_published"
    assert h.get_constructor_drivers(2027, 3, 1)["status"] == "available"
    assert h.get_constructor_drivers(2027, 3, 1)["data"][0]["driver_number"] == 1


def test_driver_union_and_published_history(writer):
    writer.execute("INSERT INTO driver (driver_key,name) VALUES ('hidden','Hidden'),('entry-only','Entry Only')")
    writer.execute("INSERT INTO round_lineup VALUES (4,6,2026,1,66), (1,7,2026,2,77)")
    writer.execute("INSERT INTO driver_standings VALUES (4,6,1,1,'ranked',now())")
    assert [d["driver_key"] for d in h.list_drivers(2026)["data"]] == [
        "fake-aero", "fake-birch", "fake-cedar", "fake-dusk", "fake-echo", "entry-only"]
    assert h.list_drivers(2027)["data"] == []
    history = h.get_driver_entries(2026, 1)["data"]
    assert [e["round_number"] for e in history] == [1, 2, 3]
    assert [e["constructor_name"] for e in history] == ["Example Red 2026", "Example Red 2026", "Example Blue 2026"]
    assert all(e["photo_url"].endswith("latest-blue.png") for e in history)
    assert h.get_driver_entries(2027, 1)["data"] == []
    assert h.get_driver_entries(2026, 5)["data"] == []
    writer.execute("UPDATE race SET lineup_published_at=NULL WHERE race_id=2")
    assert [e["round_number"] for e in h.get_driver_entries(2026, 1)["data"]] == [1, 3]
    writer.execute("UPDATE race SET round_number=NULL WHERE race_id=1")
    assert [e["race_id"] for e in h.get_driver_entries(2026, 1)["data"]] == [3, 1]


def test_empty_stored_season(writer):
    writer.execute("INSERT INTO season VALUES (2028)")
    for operation in (h.get_calendar, h.list_constructors, h.list_drivers):
        assert operation(2028)["status"] == "available" and operation(2028)["data"] == []
    assert h.get_next_race(2028)["data"] is None
    assert h.get_wdc(2028)["status"] == "not_published"


def test_calendar_stable_ids_revised_rounds_optional_fields(writer):
    before = h.get_calendar(2026)["data"]
    assert [r["race_id"] for r in before] == [1, 2, 3, 4, 5, 6]
    assert before[0]["city"] is before[0]["latitude"] is before[0]["longitude"] is None
    assert before[0]["sprint_start"] is None and before[3]["race_start"] is None
    assert before[4]["status"] == "cancelled" and before[5]["status"] == "postponed"
    with writer.transaction():
        writer.execute("UPDATE race SET round_number=NULL WHERE race_id IN (1,2)")
        writer.execute("UPDATE race SET round_number=2, race_start='2026-04-01Z' WHERE race_id=1")
        writer.execute("UPDATE race SET round_number=1 WHERE race_id=2")
        writer.execute("UPDATE circuit SET latitude=12.5, longitude=-30, city='Changed'")
    after = h.get_calendar(2026)["data"]
    assert [r["race_id"] for r in after] == [2, 1, 3, 4, 5, 6]
    assert after[1]["race_start"].month == 4
    assert after[1]["race_start"].tzinfo is not None
    assert after[1]["latitude"] == Decimal("12.5") and after[1]["city"] == "Changed"
    assert h.get_wdc(2026, 2)["selection"]["race_id"] == 1
    assert [r["race_id"] for r in h.get_calendar(2027)["data"]] == [7]


@pytest.mark.parametrize("status,stage,expected", [
    ("scheduled", "pending", 3), ("scheduled", "post_sprint", 3),
    ("scheduled", "post_race", 3), ("completed", "pending", 3),
    ("completed", "post_sprint", 3), ("completed", "post_race", 4),
    ("cancelled", "post_sprint", 4), ("postponed", "post_sprint", 3),
])
def test_next_holds_known_incomplete_even_after_start(writer, status, stage, expected):
    writer.execute("""UPDATE race SET status=%s, standings_stage=%s,
        standings_updated_at=CASE WHEN %s='pending' THEN NULL ELSE '2026-03-16Z'::timestamptz END
        WHERE race_id=3""", (status, stage, stage))
    writer.execute("UPDATE race SET race_start='2026-03-22Z' WHERE race_id=4")
    result = h.get_next_race(2026)
    assert result["status"] == "available" and result["data"]["race_id"] == expected
    assert result["selection"]["race_id"] == expected


def test_next_untimed_rescheduled_ties_and_no_candidate(writer):
    writer.execute("UPDATE race SET race_start=NULL WHERE race_id=3")
    assert h.get_next_race(2026)["data"] is None
    writer.execute("UPDATE race SET race_start='2026-04-01Z' WHERE race_id IN (4,5,6)")
    assert h.get_next_race(2026)["data"]["race_id"] == 4  # ID tie-break; cancellation skipped.
    writer.execute("UPDATE race SET race_start='2026-03-01Z' WHERE race_id=6")
    assert h.get_next_race(2026)["data"]["race_id"] == 6  # Rescheduled postponement eligible.
    assert h.get_next_race(2027)["data"] is None


def test_representative_plans(writer, request):
    from psycopg import ClientCursor

    plans = []
    with database.read_connection() as connection:
        # EXPLAIN the production SQL itself, preserving parameters and avoiding a copied query.
        class ExplainCursor(ClientCursor):
            def execute(self, query, params=None, **kwargs):
                return super().execute("EXPLAIN (FORMAT JSON) " + query, params, **kwargs)

        connection.cursor_factory = ExplainCursor
        for query, args in ((dao.wdc, (3,)), (dao.wcc, (3,)), (dao.next_race, (2026,))):
            plan = query(connection, *args)
            assert plan
            plans.append({"query": query.__name__, "plan": plan})
    request.node.user_properties.append(("production_explain_plans", str(plans)))
