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
- `handler-snapshot` — actual WDC/WCC/constructor handlers do not mix versions
  when a writer commits between their metadata and payload queries.
- `read-context` — direct read-context writes are refused, connections close on
  success/error, query errors propagate, and DSN options preserve isolated scope.

## How to get to it (user POV)

- Publish fictional complete updates in a PostgreSQL transaction and read through
  separate connections and the actual M2 handlers/context.
- No production ingestion route exists. This verifies the database boundary that
  the later writer must use, not scraper freshness, authorization, or replay handling.

## Driving it with Docker Compose and Pytest

Preconditions: complete Launch and Doctor. The fixture provides a post-sprint
Example Sprint snapshot with WDC, WCC, and publication metadata.

- **Drive transaction scenarios.** Run
  `docker compose -p $project --profile test run --rm --no-deps --volume "${evidence}:/evidence" tests pytest -v tests/test_transactions.py tests/test_read_connection.py tests/test_schema.py::test_lineup_and_standings_publication_are_independent --junitxml=/evidence/transactions.xml`.
  Require exit 0 and all selected tests passing.
- **Observe failure.** The writer changes WDC and metadata, then an invalid WCC
  position fails. Independent observer and writer reads must both equal the
  original committed snapshot after rollback.
- **Observe success.** Another case commits corrected decimal totals and post-race
  metadata; an independent observer sees the complete new state. A repeatable-read
  reader keeps the old state until its transaction ends.
- **Observe publication independence.** A lineup can remain unpublished while
  standings exist, or publish while standings remain pending.
- **Observe real handler reads.** The interleaving cases commit through a real
  independent writer between handler metadata and payload queries; the response
  remains on one snapshot and the following handler call sees the new state.
- **Observe managed scope.** The real read context is already in a transaction,
  rejects a direct INSERT, preserves schema URL options with spaces, enforces
  deadlines, and closes on normal/error exits. It is not a mocked connection.

## Gotchas

- Keep deterministic connection steps. Sleeps are not reliable concurrency proof.
- Deadline checks assert configured connection/statement/lock settings. They do
  not deliberately wait for a slow or blocked query to time out; do not report
  those timing/failure scenarios as exercised by this recipe.
- Do not turn these fixtures into a production writer or add test-only HTTP routes.
- Foreign keys/checks cannot prove complete WDC/WCC datasets. These cases do not
  certify source completeness, stale-data rejection, or cross-request snapshot pinning.
- If the fixture no longer includes a post-sprint snapshot, report that unmet
  precondition rather than weakening the update/rollback assertions.
