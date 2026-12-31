# Trackside verification map

This is the maintained map for the database foundation, production read layer,
and read-only HTTP API. Read
[SKILL.md](../SKILL.md) for launch, doctor, evidence, and cleanup. Each feature
recipe uses that run's concrete `$project` and `$evidence` values.

## Baseline preconditions

- Docker Desktop uses its Linux engine and Compose configuration validates.
- A uniquely owned verification Compose project has only its disposable `test-db`.
- Doctor confirms Python 3.12, PostgreSQL 17, the test identity, revision `0001`,
  and eight domain tables. No host PostgreSQL or Python is required.
- The image was built from the current checkout. Per-test schemas receive
  `tests/fixtures/synthetic.sql` automatically; public/development are not seeded.

## Driving conventions

- Use named tests/files below. Do not replace a failing journey with a convenient
  passing test or remove a seed precondition to get green.
- Check exit codes immediately. Record feature IDs, actions, and observed state.
- Full verification runs all seven current test files, including `test_api.py`;
  feature selection alone is partial proof.
- Use distinct JUnit filenames for focused runs so evidence is not overwritten.
- Missing fixtures/preconditions are failures with a reason in the feature's
  Gotchas, not permission to weaken assertions.

## Features

- [Migrations and isolation](migrations-and-isolation.md) — configuration,
  runtime identity, repeatable migration, rejected unsafe targets, rollback.
- [Schema integrity](schema-integrity.md) — keys, same-season links, required
  fields, classifications, decimals, coordinates, and historical protection.
- [Historical lineups](historical-lineups.md) — transfers, returns, GP entries,
  current photos, inactive standings rows, and independent WCC totals.
- [Snapshot transactions](snapshot-transactions.md) — independent publication
  metadata, failed-write rollback, actual handler snapshots, direct write refusal,
  and connection cleanup.
- [Production read queries](read-queries.md) — actual standings/entry handlers,
  selection states, historical display fallback, and native result contracts.
- [Calendar selection](calendar-selection.md) — actual calendar/next-race handlers,
  rescheduling, held current events, and no-candidate behavior.
- [HTTP API](http-api.md) — all nine read routes, request validation, publication
  states, resource errors, exact JSON decimals, OpenAPI, database failures, and
  connection cleanup against real PostgreSQL.
