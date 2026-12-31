# Calendar and next-race selection

An application caller sees the revised season calendar and keeps the current GP
featured until both completion and post-race standings publication are confirmed.

## Sub-features

- `calendar` — all selected-season events, circuit metadata, cancellations, and unknown times survive.
- `revisions` — changed dates/rounds retain race identity and historical links.
- `held-event` — a past start or completed status alone does not advance the slot.
- `candidate` — cancelled and untimed events do not block known-time candidates;
  rescheduling restores eligibility and ties use stable race IDs.
- `no-candidate` — an existing season can return available with data=None.

## How to get to it (user POV)

- Call `trackside.handlers.get_calendar(season)` or `get_next_race(season)`.
- Existing production-query integration cases drive both functions. Their HTTP
  routes are covered in [http-api.md](http-api.md); there is no live race-status feed.

## Driving it with Docker Compose and Pytest

Preconditions: complete Launch/Doctor. The seed has completed, post-sprint,
upcoming, cancelled, postponed, and next-season events; cases set their own
known-time/rescheduling conditions without changing the system clock.

- **Drive calendar rules.** Run
  `docker compose -p $project --profile test run --rm --no-deps --volume "${evidence}:/evidence" tests pytest -v tests/test_queries.py::test_calendar_stable_ids_revised_rounds_optional_fields tests/test_queries.py::test_next_holds_known_incomplete_even_after_start tests/test_queries.py::test_next_untimed_rescheduled_ties_and_no_candidate tests/test_queries.py::test_empty_stored_season --junitxml=/evidence/calendar.xml`.
  Require exit 0 and every selected case passing.
- **Observe revisions.** The calendar case swaps rounds, changes the date/location,
  and asserts the same stable event IDs and requested-season boundaries.
- **Observe completion boundary.** The parameterized case distinguishes every
  relevant completion/publication combination, including completed-awaiting-results.
- **Observe candidates.** The actual handler skips cancellation and unknown start
  times, chooses deterministic ties, accepts a rescheduled postponement, and
  returns None when no candidate exists.

## Gotchas

- Do not add a future-only timestamp filter: that would erase the ongoing event.
- Unknown times remain in the calendar; do not invent a chronological position.
- The SQL does not calculate whether a race finished or fetch live status. It
  relies on stored status/publication fields that later ingestion must update.
- Empty season data is not an unknown season; verify both contracts.
