# Schema integrity

A database client can store valid championship records while PostgreSQL rejects
invalid relationships, duplicate keys, invalid values, and destructive history removal.

## Sub-features

- `keys` — identity/source keys, combined standings keys, and round/number uniqueness.
- `same-season` — both race and constructor composite foreign keys reject mismatches.
- `classification` — ranked positions are positive; explicitly unranked/excluded
  positions are null, and missing required facts cannot slip through SQL NULL checks.
- `values` — finite exact decimal points, valid coordinates and 1–99 driver numbers.
- `history-protection` — referenced historical parents cannot be cascade-deleted.
- `calendar-storage` — nullable rounds/times and transactional round renumbering.

## How to get to it (user POV)

- Apply the schema through Alembic, then insert/update records through PostgreSQL.
- The existing schema integration cases exercise those SQL boundaries with
  fictional records; there is no HTTP create/update endpoint in Milestone 1.

## Driving it with Docker Compose and Pytest

Preconditions: complete Launch and Doctor; the fixture is automatically seeded
into each test's unique schema by `tests/conftest.py`.

- **Drive storage boundaries.** Run
  `docker compose -p $project --profile test run --rm --no-deps --volume "${evidence}:/evidence" tests pytest -v tests/test_schema.py --junitxml=/evidence/schema.xml`.
  Require exit 0 and every collected case passing.
- **Observe rejected writes.** Constraint cases assert the actual PostgreSQL
  exception and relevant constraint. Invalid SQL runs in savepoints so one
  expected error does not corrupt subsequent observations.
- **Observe accepted state.** Optional-field and decimal cases read stored rows;
  renumbering compares stable race IDs and entry references before/after.
- **Inspect teardown.** Run the SKILL.md side-effect query and require zero test
  schemas. Save output and the JUnit file before owned-instance cleanup.

## Gotchas

- Do not use SQLite, mocked connections, source-text checks, or merely counting
  migration tables as substitutes for constraint behavior.
- Negative and fractional corrected points are valid. NaN/infinities are not.
- Multiple null round numbers are valid; duplicate assigned season/rounds are not.
- Required NOT NULL fields and conditional null positions are different contracts.
- A successful storage test does not verify a production API serializer.
