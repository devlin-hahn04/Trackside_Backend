# Historical lineups

A championship reader retains one driver identity across transfers, can inspect
earlier GP entry relationships, and does not lose classified drivers who missed a GP.

## Sub-features

- `transfer` — Aero moves from Red to Blue while retaining the driver identity.
- `substitute-return` — Cedar replaces Birch for one round; Birch returns later.
- `historical-photo` — an old entry still references its old team while the driver
  record supplies the latest photo.
- `inactive-sprint-only` — official WDC rows can exist without a matching GP entry.
- `independent-wcc` — team totals are not reconstructed from current driver totals.

## How to get to it (user POV)

- Query the seeded PostgreSQL relationships after migration.
- The automated entries are historical-fixture SQL checks and the actual M2
  standings/history handlers. The HTTP history endpoints are covered separately
  in [http-api.md](http-api.md).

## Driving it with Docker Compose and Pytest

Preconditions: complete Launch and Doctor. The fictional seed contains Aero,
Birch, Cedar, Dusk, Echo, both seasons, and the Example Sprint weekend.

- **Drive history.** Run
  `docker compose -p $project --profile test run --rm --no-deps --volume "${evidence}:/evidence" tests pytest -v tests/test_schema.py::test_fixture_relationships_and_current_photo tests/test_schema.py::test_wcc_is_independent_of_current_driver_totals tests/test_queries.py::test_wdc_official_order_inactive_sprint_and_display tests/test_queries.py::test_unknown_current_lineup_hides_raw_entry_and_uses_earlier tests/test_queries.py::test_fallback_excludes_unpublished_future_other_season_and_unassigned tests/test_queries.py::test_driver_union_and_published_history tests/test_queries.py::test_wcc_independent_exact_corrected_totals --junitxml=/evidence/history.xml`.
  Require exit 0 and all selected tests passing.
- **Observe relationships.** The real SQL reads Aero's Red/Red/Blue entries with
  numbers 12/13/14 and the same latest Blue photo, then Birch/Cedar/Birch entries.
- **Observe retained classification.** The standings LEFT JOIN keeps classified
  drivers without GP entries and preserves supplied position order.
- **Observe independent WCC.** The fixture check compares stored team totals with
  deliberately different current-driver sums. The production-handler case then
  changes WDC totals and verifies `get_wcc()` still reads the separately stored,
  precisely corrected constructor points rather than recalculating them.

## Gotchas

- A DNS entry is documented in the seed, not stored as a DNS result field. Entry
  does not prove a start or finish. Do not claim this journey verifies race results.
- Fixtures live only inside each test schema. Public or development tables being
  empty does not mean the seed failed.
- Missing fictional identities/events must fail with the missing precondition;
  do not change expected results to match an incomplete seed.
- M2 cases exercise the actual Python handlers, including publication gating and
  labelled fallback. They do not prove HTTP transport or JSON encoding without
  the API recipe.
