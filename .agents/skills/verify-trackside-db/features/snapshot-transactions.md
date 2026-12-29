# Snapshot transactions

A reader sees complete committed championship snapshots. A failed team write
does not leave driver standings or publication metadata partially updated.

## Sub-features

- `independent-publication` — lineup and standings publication metadata can differ.
- `rollback` — failing WCC validation rolls back the preceding WDC/metadata writes.
- `atomic-visibility` — independent readers see old state before commit and new
  WDC/WCC/stage values after successful commit.
- `repeatable-read` — a reader already inside a snapshot keeps its original view
  while another connection commits, then sees new state in a later transaction.

## How to get to it (user POV)

- Publish fictional complete updates in a PostgreSQL transaction and read from
  separate connections through the existing transaction integration tests.
- No production ingestion route exists. This verifies the database boundary that
  the later writer must use, not scraper freshness, authorization, or replay handling.

## Driving it with Docker Compose and Pytest

Preconditions: complete Launch and Doctor. The fixture provides a post-sprint
Example Sprint snapshot with WDC, WCC, and publication metadata.

- **Drive transaction scenarios.** Run
  `docker compose -p $project --profile test run --rm --no-deps --volume "${evidence}:/evidence" tests pytest -v tests/test_transactions.py tests/test_schema.py::test_lineup_and_standings_publication_are_independent --junitxml=/evidence/transactions.xml`.
  Require exit 0 and all three tests passing.
- **Observe failure.** The writer changes WDC and metadata, then an invalid WCC
  position fails. Independent observer and writer reads must both equal the
  original committed snapshot after rollback.
- **Observe success.** Another case commits corrected decimal totals and post-race
  metadata; an independent observer sees the complete new state. A repeatable-read
  reader keeps the old state until its transaction ends.
- **Observe publication independence.** A lineup can remain unpublished while
  standings exist, or publish while standings remain pending.

## Gotchas

- Keep deterministic connection steps. Sleeps are not reliable concurrency proof.
- Do not turn these fixtures into a production writer or add test-only HTTP routes.
- Foreign keys/checks cannot prove complete WDC/WCC datasets. These cases do not
  certify source completeness, stale-data rejection, or cross-request snapshot pinning.
- If the fixture no longer includes a post-sprint snapshot, report that unmet
  precondition rather than weakening the update/rollback assertions.
