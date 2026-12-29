-- Entirely fictional identities and events. Run only in an isolated test schema.
INSERT INTO season (year) VALUES (2026), (2027);
INSERT INTO driver (driver_key, name, photo_url, updated_at) VALUES
    ('fake-aero', 'Aero Example', 'https://example.invalid/latest-blue.png', '2026-03-10Z'),
    ('fake-birch', 'Birch Example', NULL, '2026-03-10Z'),
    ('fake-cedar', 'Cedar Substitute', NULL, '2026-03-10Z'),
    ('fake-dusk', 'Dusk Inactive', NULL, '2026-03-10Z'),
    ('fake-echo', 'Echo Sprint Only', NULL, '2026-03-10Z');
INSERT INTO season_constructor (season_year, constructor_key, name, logo_url) VALUES
    (2026, 'fake-red', 'Example Red 2026', NULL),
    (2026, 'fake-blue', 'Example Blue 2026', 'https://example.invalid/blue.png'),
    (2027, 'fake-red', 'Example Red 2027', NULL);
INSERT INTO circuit (circuit_key, name, country, city, latitude, longitude) VALUES
    ('fake-loop', 'Example Loop', 'Exampleland', NULL, NULL, NULL);
INSERT INTO race (season_year, circuit_id, round_number, name, race_start, has_sprint,
                  sprint_start, status, standings_stage, standings_updated_at, lineup_published_at)
SELECT v.season_year, c.circuit_id, v.round_number, v.name, v.start::timestamptz,
       v.sprint, NULL, v.status, v.stage, v.published::timestamptz, v.lineup::timestamptz
FROM circuit c CROSS JOIN (VALUES
    (2026, 1, 'Example One', '2026-03-01 14:00Z', false, 'completed', 'post_race', '2026-03-01 18:00Z', '2026-02-28 12:00Z'),
    (2026, 2, 'Example Two', '2026-03-08 14:00Z', false, 'completed', 'post_race', '2026-03-08 18:00Z', '2026-03-07 12:00Z'),
    (2026, 3, 'Example Sprint', '2026-03-15 14:00Z', true, 'scheduled', 'post_sprint', '2026-03-14 18:00Z', '2026-03-14 12:00Z'),
    (2026, 4, 'Example Upcoming', NULL, false, 'scheduled', 'pending', NULL, NULL),
    (2026, NULL, 'Example Cancelled', NULL, false, 'cancelled', 'pending', NULL, NULL),
    (2026, NULL, 'Example Postponed', NULL, false, 'postponed', 'pending', NULL, NULL),
    (2027, 1, 'Example Next Season', NULL, false, 'scheduled', 'pending', NULL, NULL)
) AS v(season_year, round_number, name, start, sprint, status, stage, published, lineup)
WHERE c.circuit_key = 'fake-loop';

-- Aero transfers Red -> Blue and changes number. Birch is replaced for one round.
-- Dusk's round-one GP entry is a DNS. Entry does not assert a start or a finish;
-- the domain intentionally has no DNS flag or per-driver race result.
INSERT INTO round_lineup (race_id, driver_id, season_year, constructor_id, driver_number)
SELECT r.race_id, d.driver_id, r.season_year, c.constructor_id, v.number
FROM (VALUES
    (2026, 1, 'fake-aero', 'fake-red', 12),
    (2026, 1, 'fake-birch', 'fake-blue', 22),
    (2026, 1, 'fake-dusk', 'fake-red', 44),
    (2026, 2, 'fake-aero', 'fake-red', 13),
    (2026, 2, 'fake-cedar', 'fake-blue', 33),
    (2026, 3, 'fake-aero', 'fake-blue', 14),
    (2026, 3, 'fake-birch', 'fake-red', 22),
    (2027, 1, 'fake-aero', 'fake-red', 1)
) AS v(year, round, driver, team, number)
JOIN race r ON (r.season_year, r.round_number) = (v.year, v.round)
JOIN driver d ON d.driver_key = v.driver
JOIN season_constructor c ON (c.season_year, c.constructor_key) = (v.year, v.team);

-- Official order is supplied, not inferred from points; totals include corrections.
-- Dusk remains classified while inactive. Echo has sprint points but no GP entry.
INSERT INTO driver_standings (race_id, driver_id, points, position, classification_status, updated_at)
SELECT r.race_id, d.driver_id, v.points, v.position, v.status, '2026-03-14 18:00Z'
FROM (VALUES
    (1, 'fake-aero', 25.125, 1, 'ranked'), (1, 'fake-birch', 18, 2, 'ranked'),
    (1, 'fake-dusk', 0, NULL, 'unranked'),
    (2, 'fake-aero', 50.125, 1, 'ranked'), (2, 'fake-birch', 18, 2, 'ranked'),
    (2, 'fake-cedar', 1.5, 3, 'ranked'), (2, 'fake-dusk', -0.125, NULL, 'excluded'),
    (3, 'fake-aero', 100.125, 1, 'ranked'), (3, 'fake-birch', 110, 2, 'ranked'),
    (3, 'fake-cedar', 1.5, 3, 'ranked'), (3, 'fake-echo', 1.00001, 4, 'ranked'),
    (3, 'fake-dusk', -0.125, NULL, 'excluded')
) AS v(round, driver, points, position, status)
JOIN race r ON r.season_year = 2026 AND r.round_number = v.round
JOIN driver d ON d.driver_key = v.driver;
INSERT INTO constructor_standings (race_id, constructor_id, season_year, points, position, classification_status, updated_at)
SELECT r.race_id, c.constructor_id, 2026, v.points, v.position, 'ranked', '2026-03-14 18:00Z'
FROM (VALUES
    (1, 'fake-red', 24.75, 1), (1, 'fake-blue', 18, 2),
    (2, 'fake-red', 49.75, 1), (2, 'fake-blue', 19.5, 2),
    (3, 'fake-red', 60.375, 1), (3, 'fake-blue', 59.5, 2)
) AS v(round, team, points, position)
JOIN race r ON r.season_year = 2026 AND r.round_number = v.round
JOIN season_constructor c ON c.season_year = 2026 AND c.constructor_key = v.team;
