"""Fixed, parameterized read SQL on the caller's snapshot. No connection ownership."""


def seasons(connection):
    return connection.execute("SELECT year FROM season ORDER BY year DESC").fetchall()


def season(connection, year):
    return connection.execute("SELECT year FROM season WHERE year = %s", (year,)).fetchone()


def selected_race(connection, year, round_number):
    return connection.execute("""
        SELECT race_id, round_number, standings_stage, standings_updated_at, lineup_published_at
        FROM race WHERE season_year = %s
          AND ((%s::integer IS NOT NULL AND round_number = %s)
            OR (%s::integer IS NULL AND round_number IS NOT NULL AND standings_stage <> 'pending'))
        ORDER BY round_number DESC LIMIT 1
    """, (year, round_number, round_number, round_number)).fetchone()


def wdc(connection, race_id):
    return connection.execute("""
        SELECT d.driver_id, d.driver_key, d.name, d.photo_url,
               s.points, s.position, s.classification_status,
               CASE WHEN r.lineup_published_at IS NULL THEN 'unknown'
                    WHEN e.driver_id IS NULL THEN 'not_entered' ELSE 'entered' END AS entry_status,
               e.driver_number AS represented_number,
               c.constructor_id AS represented_id, c.constructor_key AS represented_key,
               c.name AS represented_name, c.logo_url AS represented_logo_url,
               p.driver_number AS previous_number,
               p.constructor_id AS previous_id, p.constructor_key AS previous_key,
               p.name AS previous_name, p.logo_url AS previous_logo_url
        FROM driver_standings s
        JOIN race r ON r.race_id = s.race_id
        JOIN driver d ON d.driver_id = s.driver_id
        LEFT JOIN round_lineup e ON e.race_id = r.race_id AND e.driver_id = d.driver_id
                                    AND r.lineup_published_at IS NOT NULL
        LEFT JOIN season_constructor c ON c.constructor_id = e.constructor_id
        LEFT JOIN LATERAL (
            SELECT old.driver_number, team.constructor_id, team.constructor_key, team.name, team.logo_url
            FROM round_lineup old
            JOIN race earlier ON earlier.race_id = old.race_id
            JOIN season_constructor team ON team.constructor_id = old.constructor_id
            WHERE old.driver_id = d.driver_id AND earlier.season_year = r.season_year
              AND earlier.round_number < r.round_number AND earlier.lineup_published_at IS NOT NULL
            ORDER BY earlier.round_number DESC LIMIT 1
        ) p ON e.driver_id IS NULL
        WHERE s.race_id = %s AND r.standings_stage <> 'pending'
        ORDER BY s.position NULLS LAST, d.driver_id
    """, (race_id,)).fetchall()


def wcc(connection, race_id):
    return connection.execute("""
        SELECT c.constructor_id, c.constructor_key, c.name, c.logo_url,
               s.points, s.position, s.classification_status
        FROM constructor_standings s
        JOIN race r ON r.race_id = s.race_id
        JOIN season_constructor c ON c.constructor_id = s.constructor_id
        WHERE s.race_id = %s AND r.standings_stage <> 'pending'
        ORDER BY s.position NULLS LAST, c.constructor_id
    """, (race_id,)).fetchall()


def constructors(connection, year):
    return connection.execute("""
        SELECT constructor_id, constructor_key, name, logo_url
        FROM season_constructor WHERE season_year = %s ORDER BY constructor_id
    """, (year,)).fetchall()


def constructor(connection, year, constructor_id):
    return connection.execute("""
        SELECT constructor_id FROM season_constructor WHERE season_year = %s AND constructor_id = %s
    """, (year, constructor_id)).fetchone()


def constructor_drivers(connection, race_id, constructor_id):
    return connection.execute("""
        SELECT d.driver_id, d.driver_key, d.name, d.photo_url, e.driver_number
        FROM round_lineup e JOIN driver d ON d.driver_id = e.driver_id
        JOIN race r ON r.race_id = e.race_id
        WHERE e.race_id = %s AND e.constructor_id = %s AND r.lineup_published_at IS NOT NULL
        ORDER BY d.driver_id
    """, (race_id, constructor_id)).fetchall()


def drivers(connection, year):
    return connection.execute("""
        SELECT d.driver_id, d.driver_key, d.name, d.photo_url FROM driver d
        JOIN (
            SELECT s.driver_id FROM driver_standings s JOIN race r ON r.race_id = s.race_id
            WHERE r.season_year = %s AND r.standings_stage <> 'pending'
            UNION
            SELECT e.driver_id FROM round_lineup e JOIN race r ON r.race_id = e.race_id
            WHERE r.season_year = %s AND r.lineup_published_at IS NOT NULL
        ) referenced ON referenced.driver_id = d.driver_id ORDER BY d.driver_id
    """, (year, year)).fetchall()


def driver(connection, driver_id):
    return connection.execute("SELECT driver_id FROM driver WHERE driver_id = %s", (driver_id,)).fetchone()


def driver_entries(connection, year, driver_id):
    return connection.execute("""
        SELECT r.race_id, r.round_number, r.name AS race_name, r.lineup_published_at,
               d.driver_id, d.driver_key, d.name, d.photo_url, e.driver_number,
               c.constructor_id, c.constructor_key, c.name AS constructor_name, c.logo_url
        FROM round_lineup e JOIN race r ON r.race_id = e.race_id
        JOIN driver d ON d.driver_id = e.driver_id
        JOIN season_constructor c ON c.constructor_id = e.constructor_id
        WHERE r.season_year = %s AND e.driver_id = %s AND r.lineup_published_at IS NOT NULL
        ORDER BY r.round_number NULLS LAST, r.race_id
    """, (year, driver_id)).fetchall()


CALENDAR_SQL = """
    SELECT r.race_id, r.season_year, r.round_number, r.name, r.race_start,
           r.has_sprint, r.sprint_start, r.status, r.standings_stage,
           r.standings_updated_at, r.lineup_published_at,
           c.circuit_id, c.circuit_key, c.name AS circuit_name, c.country, c.city,
           c.latitude, c.longitude
    FROM race r JOIN circuit c ON c.circuit_id = r.circuit_id
    WHERE r.season_year = %s
"""


def calendar(connection, year):
    return connection.execute(
        CALENDAR_SQL + " ORDER BY r.round_number NULLS LAST, r.race_id", (year,)
    ).fetchall()


def next_race(connection, year):
    return connection.execute(CALENDAR_SQL + """
        AND r.race_start IS NOT NULL AND r.status <> 'cancelled'
        AND NOT (r.status = 'completed' AND r.standings_stage = 'post_race')
        ORDER BY r.race_start, r.race_id LIMIT 1
    """, (year,)).fetchone()
