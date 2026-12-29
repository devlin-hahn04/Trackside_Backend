# Migrations and isolation

A developer creates the schema explicitly, can repeat the upgrade safely, and
can run failure tests without mutating development storage.

## Sub-features

- `migration-cli` — the real Alembic CLI upgrades the owned empty test database.
- `migration-repeat` — repeating upgrade retains the current revision/schema.
- `migration-rollback` — a deliberate collision during the real initial revision
  leaves no partial tables or revision marker committed.
- `target-refusal` — unsafe URLs and mismatched server identities are rejected
  before mutation; configuration does not interpolate credentials through INI.
- `runtime` — Python/PostgreSQL majors and configured deadlines match the project.

## How to get to it (user POV)

- Use README's explicit `alembic upgrade head` / `alembic current` workflow.
- Use the verification Launch to exercise that CLI in an owned test instance,
  then run the existing configuration/migration tests for failure cases.

## Driving it with Docker Compose and Pytest

Preconditions: complete Launch and Doctor from SKILL.md; the test identity and
concrete `$project`/`$evidence` have been recorded.

- **Repeat migration.** Run the Launch Alembic upgrade command a second time,
  then run `docker compose -p $project --profile test run --rm --no-deps -e DATABASE_URL=postgresql://trackside_test:isolated-test-only@test-db:5432/trackside_test tests alembic current`.
  Require exit 0 and `0001 (head)`. Doctor must still list the same nine tables.
- **Exercise failure/isolation boundaries.** Run
  `docker compose -p $project --profile test run --rm --no-deps --volume "${evidence}:/evidence" tests pytest -v tests/test_config.py tests/test_migrations.py --junitxml=/evidence/migrations.xml`.
  Require every selected test to pass and record its exit code.
- **Observe rollback.** `test_failed_initial_migration_rolls_back_partial_schema`
  runs the real revision with an intentional collision; an independent connection
  asserts no season/driver/constructor/race partial schema or version row remains.
  `test_upgrade_rerun_and_isolated_downgrade` verifies an isolated reset/re-upgrade.

## Gotchas

- `dev-db:5432` is the internal development address; `localhost:55432` is for
  Windows clients. The verification CLI uses `test-db:5432`, never either dev URL.
- Never point downgrade/reset at development. The mapped downgrade case is
  already protected by the test-target guard and unique test schema.
- `alembic current` alone is insufficient; inspect tables and drive the tests.
- Mocked refusal tests prove the guard only. Real migration/runtime tests and the
  CLI invocation provide PostgreSQL proof.
