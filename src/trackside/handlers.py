"""Native read envelopes. Decimal and aware datetime values are not serialized here.

Every operation owns one connection and one repeatable-read, read-only snapshot.
Malformed selections raise ValueError; missing identities raise ResourceNotFound.
Database errors propagate. Collections have available status even when empty,
except standings/lineups whose publication is explicitly unknown.
"""

from trackside import dao, db


class ResourceNotFound(LookupError):
    def __init__(self, resource):
        self.resource = resource
        self.code = resource + "_not_found"
        super().__init__(self.code)


def _positive(value, name, minimum=1, maximum=2147483647):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer from {minimum} to {maximum}")


def _selection(connection, season, round):
    _positive(season, "season", 2014, 32767)
    if round is not None:
        _positive(round, "round", maximum=32767)
    if dao.season(connection, season) is None:
        raise ResourceNotFound("season")
    race = dao.selected_race(connection, season, round)
    if round is not None and race is None:
        raise ResourceNotFound("round")
    return race


def _envelope(season, data, race=None, status="available"):
    return {
        "status": status,
        "selection": {"season": season, "round": race["round_number"] if race else None,
                      "race_id": race["race_id"] if race else None},
        "publication": {key: race[key] if race else None for key in
                        ("standings_stage", "standings_updated_at", "lineup_published_at")},
        "data": data,
    }


def _team(row, prefix):
    team = {key: row.pop(prefix + suffix) for key, suffix in
            (("constructor_id", "_id"), ("constructor_key", "_key"),
             ("name", "_name"), ("logo_url", "_logo_url"))}
    return team if team["constructor_id"] is not None else None


def list_seasons():
    with db.read_connection() as connection:
        return _envelope(None, dao.seasons(connection))


def get_wdc(season, round=None):
    with db.read_connection() as connection:
        race = _selection(connection, season, round)
        available = race is not None and race["standings_stage"] != "pending"
        rows = dao.wdc(connection, race["race_id"]) if available else []
        for row in rows:
            represented = _team(row, "represented")
            previous = _team(row, "previous")
            previous_number = row.pop("previous_number")
            row.update(represented_team=represented, display_team=represented or previous,
                       display_number=row["represented_number"] if represented else previous_number,
                       display_source="current_entry" if represented else
                       "previous_entry_this_season" if previous else None)
        return _envelope(season, rows, race, "available" if available else "not_published")


def get_wcc(season, round=None):
    with db.read_connection() as connection:
        race = _selection(connection, season, round)
        available = race is not None and race["standings_stage"] != "pending"
        rows = dao.wcc(connection, race["race_id"]) if available else []
        return _envelope(season, rows, race, "available" if available else "not_published")


def list_constructors(season):
    with db.read_connection() as connection:
        _selection(connection, season, None)
        return _envelope(season, dao.constructors(connection, season))


def get_constructor_drivers(season, constructor_id, round=None):
    _positive(constructor_id, "constructor_id")
    with db.read_connection() as connection:
        race = _selection(connection, season, round)
        if dao.constructor(connection, season, constructor_id) is None:
            raise ResourceNotFound("constructor")
        available = race is not None and race["lineup_published_at"] is not None
        rows = dao.constructor_drivers(connection, race["race_id"], constructor_id) if available else []
        return _envelope(season, rows, race, "available" if available else "not_published")


def list_drivers(season):
    with db.read_connection() as connection:
        _selection(connection, season, None)
        return _envelope(season, dao.drivers(connection, season))


def get_driver_entries(season, driver_id):
    _positive(driver_id, "driver_id")
    with db.read_connection() as connection:
        _selection(connection, season, None)
        if dao.driver(connection, driver_id) is None:
            raise ResourceNotFound("driver")
        return _envelope(season, dao.driver_entries(connection, season, driver_id))


def get_calendar(season):
    with db.read_connection() as connection:
        _selection(connection, season, None)
        return _envelope(season, dao.calendar(connection, season))


def get_next_race(season):
    with db.read_connection() as connection:
        _selection(connection, season, None)
        race = dao.next_race(connection, season)
        return _envelope(season, race, race)
