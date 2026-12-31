# Production read queries

An application caller selects a season/round and receives officially ordered,
joined championship records with truthful publication and GP-entry states.

## Sub-features

- `selection` — latest means highest published official round, not latest correction time.
- `unavailable` — unknown resources raise ResourceNotFound; unpublished standings
  and selected constructor lineups return not_published. Existing collections,
  calendars, and next-race lookups remain available, including empty results.
- `validation` — malformed selections raise ValueError. Seasons are integers in
  2014–32767, rounds in 1–32767, and IDs in 1–2147483647; booleans are not integers
  at this boundary. A valid numeric ID that does not exist is not a validation error.
- `reference-lists` — stored seasons are newest first; constructors are scoped to
  the selected season with stable identity ordering.
- `wdc` — inactive/sprint-only drivers survive; historical teams and latest photos
  coexist; earlier-entry display fallback never leaks future/unpublished/other-season data.
- `wcc` — exact independent totals and classification order survive corrections.
- `entries` — constructor defaults match the standings round; driver history and
  season-driver lists expose only published entries/standings.
- `native-contract` — Decimal/datetime/None values remain native in handlers;
  the HTTP boundary serializes them separately.

## How to get to it (user POV)

- Call the season-scoped `trackside.handlers` functions listed in README with an explicit season.
- The season-independent `list_seasons()` takes no selection. `list_constructors(season)`
  supplies season-specific team identities/branding. Calendar and next-race
  behavior is mapped separately in [calendar-selection.md](calendar-selection.md).
- The supported harness calls those exact functions against guarded seeded
  PostgreSQL, not copied SQL or a fake endpoint. HTTP serialization and status
  checks are mapped in [http-api.md](http-api.md).

## Driving it with Docker Compose and Pytest

Preconditions: complete Launch/Doctor in SKILL.md. `read_target` derives the
application URL from an already verified test target and its unique seeded schema.

- **Drive actual handlers.** Run
  `docker compose -p $project --profile test run --rm --no-deps --volume "${evidence}:/evidence" tests pytest -v tests/test_queries.py --junitxml=/evidence/queries.xml`.
  Require all selected cases to pass, and retain the actual JUnit output.
- **Observe selections.** Cases correct an older round's timestamp, add hidden
  pending rows, and request unknown/empty seasons and explicit rounds. Expected
  metadata and data differ without a silent fallback.
- **Observe input and reference lists.** The same cases exercise the actual
  season/constructor handlers, reject malformed and out-of-range selections,
  accept SMALLINT boundaries, and distinguish a valid-but-missing INTEGER ID.
- **Observe display.** Cases read current entries, published absences, and unknown
  lineups; only permitted earlier entries supply labelled display fields.
- **Observe native results.** Cases assert precise Decimal corrections, aware
  datetimes, None fields, official order, and stable envelope/row keys.
- **Inspect plans.** The diagnostic case records full JSON EXPLAIN trees from the
  actual DAO statements in JUnit properties. This is not a performance benchmark.

## Gotchas

- Do not weaken the destructive-test guard to pass URL options. Only read_target's
  application connection URL carries the generated schema search path.
- Do not convert points to float or claim the native dictionaries are JSON.
- Publication-gated absence and an empty published result are different states.
- SQL errors and connection failures must propagate, not become not_published.
  Their live cases are in [snapshot-transactions.md](snapshot-transactions.md),
  which also drives `tests/test_read_connection.py`; query selection tests alone
  do not prove that failure boundary.
- A passing diagnostic EXPLAIN case alone is not behavioral proof. Run the real
  selection/display assertions and final full suite.
