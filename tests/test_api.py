from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from trackside import dao, db
from trackside.config import database_url
from trackside.main import app
from trackside.schemas import Classification


@pytest.fixture
def client():
    return TestClient(app)


def test_all_read_routes_return_http_envelopes(client, read_target):
    seasons = client.get("/api/v1/seasons").json()
    assert seasons == {
        "status": "available",
        "selection": {"season": None, "round": None, "race_id": None},
        "publication": {"standings_stage": None, "standings_updated_at": None, "lineup_published_at": None},
        "data": [{"year": 2027}, {"year": 2026}],
    }

    wdc = client.get("/api/v1/standings/wdc", params={"season": 2026}).json()
    assert wdc["status"] == "available"
    assert wdc["selection"] == {"season": 2026, "round": 3, "race_id": 3}
    aero = next(row for row in wdc["data"] if row["driver_key"] == "fake-aero")
    assert aero["points"] == "100.125"
    assert aero["represented_team"]["name"] == "Example Blue 2026"
    assert aero["display_team"]["name"] == "Example Blue 2026"
    cedar = next(row for row in wdc["data"] if row["driver_key"] == "fake-cedar")
    assert cedar["display_team"]["name"] == "Example Blue 2026"
    assert cedar["display_source"] == "previous_entry_this_season"
    assert cedar["represented_team"] is None and cedar["entry_status"] == "not_entered"
    echo = next(row for row in wdc["data"] if row["driver_key"] == "fake-echo")
    assert echo["display_team"] is None and echo["display_source"] is None
    dusk = next(row for row in wdc["data"] if row["driver_key"] == "fake-dusk")
    assert dusk["display_team"]["name"] == "Example Red 2026"
    assert dusk["classification_status"] == "excluded" and dusk["points"] == "-0.125"
    assert next(row for row in wdc["data"] if row["driver_key"] == "fake-echo")["points"] == "1.00001"

    historical = client.get("/api/v1/standings/wdc", params={"season": 2026, "round": 1}).json()
    old_aero = next(row for row in historical["data"] if row["driver_key"] == "fake-aero")
    assert historical["selection"] == {"season": 2026, "round": 1, "race_id": 1}
    assert old_aero["represented_team"]["name"] == "Example Red 2026"
    assert old_aero["display_team"]["name"] == "Example Red 2026"
    assert old_aero["photo_url"].endswith("latest-blue.png")

    wcc = client.get("/api/v1/standings/wcc", params={"season": 2026}).json()
    assert wcc["status"] == "available" and wcc["selection"]["round"] == 3
    assert wcc["data"][0]["points"] == "60.375"
    races = client.get("/api/v1/races", params={"season": 2026}).json()
    assert races["status"] == "available" and races["data"][-1]["status"] == "postponed"
    assert races["data"][0]["city"] is None and races["data"][0]["latitude"] is None
    next_race = client.get("/api/v1/races/next", params={"season": 2026}).json()
    assert next_race["status"] == "available" and next_race["data"]["name"] == "Example Sprint"
    constructors = client.get("/api/v1/constructors", params={"season": 2027}).json()
    assert constructors["status"] == "available" and constructors["data"][0]["name"] == "Example Red 2027"
    team = client.get("/api/v1/constructors/1/drivers", params={"season": 2026}).json()
    assert team["status"] == "available" and team["selection"]["round"] == 3
    assert [driver["name"] for driver in team["data"]] == ["Birch Example"]
    drivers = client.get("/api/v1/drivers", params={"season": 2026}).json()
    assert drivers["status"] == "available" and drivers["data"][0]["photo_url"].endswith("latest-blue.png")
    entries = client.get("/api/v1/drivers/1/entries", params={"season": 2026}).json()
    assert entries["status"] == "available"
    assert [row["round_number"] for row in entries["data"]] == [1, 2, 3]
    assert datetime.fromisoformat(entries["data"][0]["lineup_published_at"]).utcoffset().total_seconds() == 0


@pytest.mark.parametrize("path", ["/api/v1/standings/wdc", "/api/v1/standings/wcc"])
def test_standings_unpublished_default_and_explicit_round(client, read_target, path):
    missing = client.get(path, params={"season": 2027}).json()
    assert missing["status"] == "not_published" and missing["data"] == []
    assert missing["selection"] == {"season": 2027, "round": None, "race_id": None}
    assert missing["publication"]["standings_stage"] is None
    selected = client.get(path, params={"season": 2026, "round": 4}).json()
    assert selected["status"] == "not_published" and selected["data"] == []
    assert selected["selection"] == {"season": 2026, "round": 4, "race_id": 4}
    assert selected["publication"]["standings_stage"] == "pending"


def test_unpublished_constructor_drivers_and_empty_collection(client, read_target):
    for constructor_id, params, race_id, round_number in [
        (3, {"season": 2027}, None, None),
        (3, {"season": 2027, "round": 1}, 7, 1),
        (1, {"season": 2026, "round": 4}, 4, 4),
    ]:
        result = client.get(f"/api/v1/constructors/{constructor_id}/drivers", params=params).json()
        assert result["status"] == "not_published" and result["data"] == []
        assert result["selection"] == {"season": params["season"], "round": round_number, "race_id": race_id}
        assert result["publication"]["lineup_published_at"] is None
    empty = client.get("/api/v1/drivers/2/entries", params={"season": 2027}).json()
    assert empty["status"] == "available" and empty["data"] == []
    assert empty["selection"] == {"season": 2027, "round": None, "race_id": None}


def test_next_race_no_candidate_is_null(client, read_target):
    response = client.get("/api/v1/races/next", params={"season": 2014})
    assert response.status_code == 404
    response = client.get("/api/v1/races/next", params={"season": 2027})
    assert response.status_code == 200
    assert response.json()["status"] == "available" and response.json()["data"] is None


@pytest.mark.parametrize("path,params,code", [
    ("/api/v1/standings/wdc", {"season": 2014}, "season_not_found"),
    ("/api/v1/standings/wcc", {"season": 2026, "round": 99}, "round_not_found"),
    ("/api/v1/drivers/999/entries", {"season": 2026}, "driver_not_found"),
    ("/api/v1/constructors/999/drivers", {"season": 2026}, "constructor_not_found"),
    ("/api/v1/constructors/3/drivers", {"season": 2026}, "constructor_not_found"),
])
def test_resource_specific_not_found(client, read_target, path, params, code):
    response = client.get(path, params=params)
    assert response.status_code == 404
    assert response.json() == {"error": {"code": code}}


@pytest.mark.parametrize("path", [
    "/api/v1/standings/wdc", "/api/v1/standings/wcc", "/api/v1/races",
    "/api/v1/races/next", "/api/v1/constructors", "/api/v1/constructors/1/drivers",
    "/api/v1/drivers", "/api/v1/drivers/1/entries",
])
@pytest.mark.parametrize("params", [{}, {"season": "nope"}])
def test_missing_or_invalid_season_is_422_before_database(client, monkeypatch, path, params):
    def no_database():
        raise AssertionError("invalid request acquired a database connection")

    monkeypatch.setattr(db, "read_connection", no_database)
    assert client.get(path, params=params).status_code == 422


@pytest.mark.parametrize("path,params", [
    ("/api/v1/standings/wdc", {"season": 2013}),
    ("/api/v1/standings/wcc", {"season": 32768}),
    ("/api/v1/standings/wdc", {"season": 2026, "round": 0}),
    ("/api/v1/standings/wcc", {"season": 2026, "round": 32768}),
    ("/api/v1/standings/wdc", {"season": 2026, "round": "nope"}),
    ("/api/v1/constructors/0/drivers", {"season": 2026}),
    ("/api/v1/drivers/2147483648/entries", {"season": 2026}),
    ("/api/v1/drivers/not-an-id/entries", {"season": 2026}),
])
def test_invalid_http_input_is_422_before_database(client, monkeypatch, path, params):
    def no_database():
        raise AssertionError("invalid request acquired a database connection")

    monkeypatch.setattr(db, "read_connection", no_database)
    assert client.get(path, params=params).status_code == 422


def test_connection_lifecycle_across_http_results(client, read_target, monkeypatch):
    seen = []
    original = dao.season

    def observe(connection, year):
        seen.append(connection)
        return original(connection, year)

    monkeypatch.setattr(dao, "season", observe)
    assert client.get("/api/v1/races", params={"season": 2026}).status_code == 200
    assert seen[-1].closed
    response = client.get("/api/v1/races", params={"season": 2014})
    assert response.status_code == 404 and response.json() == {"error": {"code": "season_not_found"}}
    assert seen[-1].closed

    def bad_query(connection, year):
        seen.append(connection)
        connection.execute("SELECT nonexistent FROM season")

    monkeypatch.setattr(dao, "season", bad_query)
    with TestClient(app, raise_server_exceptions=False) as server:
        response = server.get("/api/v1/races", params={"season": 2026})
    assert response.status_code == 500 and response.content
    assert seen[-1].closed


def test_query_cancellation_is_sanitized_and_connection_closed(client, read_target, monkeypatch):
    seen = []
    original = dao.seasons

    def cancel(connection):
        seen.append(connection)
        connection.execute("SET LOCAL statement_timeout = '1ms'")
        connection.execute("SELECT pg_sleep(1)")
        return original(connection)

    monkeypatch.setattr(dao, "seasons", cancel)
    with TestClient(app, raise_server_exceptions=False) as server:
        response = server.get("/api/v1/seasons")
    assert response.status_code == 503
    assert response.json() == {"error": {"code": "database_unavailable"}}
    assert seen[-1].closed
    monkeypatch.setattr(dao, "seasons", original)
    assert client.get("/api/v1/seasons").status_code == 200


def test_connection_refusal_is_sanitized(client, monkeypatch, read_target):
    monkeypatch.setenv("DATABASE_URL", database_url().set(port=1).render_as_string(hide_password=False))
    response = client.get("/api/v1/seasons")
    assert response.status_code == 503
    assert response.json() == {"error": {"code": "database_unavailable"}}


def test_exact_decimal_roundtrip_and_classification_vocabulary(client, read_target):
    connect, _, _ = read_target
    with connect() as connection:
        connection.execute("""
            UPDATE driver_standings SET points = %s
            WHERE race_id = 3 AND driver_id = (SELECT driver_id FROM driver WHERE driver_key = 'fake-aero')
        """, (Decimal("12345678901234567890.123456789012345678"),))
        connection.execute("""
            UPDATE constructor_standings SET points = %s
            WHERE race_id = 3 AND constructor_id = (SELECT constructor_id FROM season_constructor
                WHERE season_year = 2026 AND constructor_key = 'fake-red')
        """, (Decimal("-98765432109876543210.987654321098765432"),))
        connection.execute("""
            UPDATE driver_standings SET position = NULL, classification_status = 'unranked'
            WHERE race_id = 3 AND driver_id = (SELECT driver_id FROM driver WHERE driver_key = 'fake-aero')
        """)
        connection.execute("""
            UPDATE constructor_standings SET position = NULL, classification_status = 'unranked'
            WHERE race_id = 3 AND constructor_id = (SELECT constructor_id FROM season_constructor
                WHERE season_year = 2026 AND constructor_key = 'fake-red')
        """)
    wdc = client.get("/api/v1/standings/wdc", params={"season": 2026}).json()["data"]
    aero = next(row for row in wdc if row["driver_key"] == "fake-aero")
    assert aero["points"] == "12345678901234567890.123456789012345678"
    assert aero["position"] is None and aero["classification_status"] == "unranked"
    wcc = client.get("/api/v1/standings/wcc", params={"season": 2026}).json()["data"]
    red = next(row for row in wcc if row["constructor_key"] == "fake-red")
    assert red["points"] == "-98765432109876543210.987654321098765432"
    assert red["position"] is None and red["classification_status"] == "unranked"

    schema = client.get("/openapi.json").json()
    for name in ("WDC", "WCC"):
        classification = schema["components"]["schemas"][name]["properties"]["classification_status"]
        assert classification["enum"] == ["ranked", "unranked", "excluded"]
        assert schema["components"]["schemas"][name]["properties"]["points"]["type"] == "string"


def test_openapi_contract(client):
    schema = client.get("/openapi.json").json()
    assert set(schema["paths"]) == {
        "/api/v1/seasons", "/api/v1/standings/wdc", "/api/v1/standings/wcc",
        "/api/v1/races", "/api/v1/races/next", "/api/v1/constructors",
        "/api/v1/constructors/{constructor_id}/drivers", "/api/v1/drivers",
        "/api/v1/drivers/{driver_id}/entries",
    }
    for path, methods in schema["paths"].items():
        assert set(methods) == {"get"}
        assert set(methods["get"]["responses"]) >= {"200", "404", "503"}
        if path != "/api/v1/seasons":
            assert "422" in methods["get"]["responses"]
    for path in [p for p in schema["paths"] if p != "/api/v1/seasons"]:
        params = {parameter["name"]: parameter for parameter in schema["paths"][path]["get"]["parameters"]}
        season_schema = params["season"]["schema"]
        assert params["season"]["required"] is True
        assert season_schema["minimum"] == 2014 and season_schema["maximum"] == 32767
    for path in ("/api/v1/standings/wdc", "/api/v1/standings/wcc", "/api/v1/constructors/{constructor_id}/drivers"):
        params = {parameter["name"]: parameter for parameter in schema["paths"][path]["get"]["parameters"]}
        assert params["round"]["required"] is False
        integer_branch = next(branch for branch in params["round"]["schema"]["anyOf"] if branch.get("type") == "integer")
        assert integer_branch["minimum"] == 1 and integer_branch["maximum"] == 32767
    for path, id_name in (("/api/v1/constructors/{constructor_id}/drivers", "constructor_id"),
                          ("/api/v1/drivers/{driver_id}/entries", "driver_id")):
        identity = next(parameter for parameter in schema["paths"][path]["get"]["parameters"] if parameter["name"] == id_name)
        assert identity["required"] is True
        assert identity["schema"]["minimum"] == 1 and identity["schema"]["maximum"] == 2147483647
    components = schema["components"]["schemas"]
    assert components["WDC"]["properties"]["points"]["type"] == "string"
    assert components["WCC"]["properties"]["points"]["type"] == "string"
    for name, nullable in (("Driver", "photo_url"), ("CalendarEvent", "race_start"), ("CalendarEvent", "latitude")):
        field = components[name]["properties"][nullable]
        assert any(branch.get("type") == "null" for branch in field["anyOf"])
    assert components["DriverEntry"]["properties"]["lineup_published_at"]["format"] == "date-time"
    for name, field in (("CalendarEvent", "sprint_start"), ("CalendarEvent", "standings_updated_at"),
                        ("CalendarEvent", "lineup_published_at"), ("Publication", "standings_updated_at"),
                        ("Publication", "lineup_published_at"), ("Selection", "round")):
        assert any(branch.get("type") == "null" for branch in components[name]["properties"][field]["anyOf"])


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_nonfinite_decimal_is_rejected(value):
    with pytest.raises(ValueError, match="finite"):
        Classification(points=Decimal(value), position=None, classification_status="excluded")
