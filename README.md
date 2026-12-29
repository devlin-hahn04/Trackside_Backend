# Trackside database foundation

Milestone 1 stores calendars, GP entry lineups and independently supplied WDC/WCC
snapshots in eight PostgreSQL tables. Python 3.12 runs Alembic and Pytest in Docker;
PostgreSQL 17 stores the data. No host Python installation is needed.

## Local setup (Windows PowerShell)

Run these commands from `C:\Documents\Trackside_Backend` with Docker Desktop's
Linux engine running. Copy `.env.example` to `.env` using your editor and replace
both password placeholders with the same secret. The example uses a URL-safe
password; percent-encode reserved characters in `DATABASE_URL` if needed.
Real environment files are Git-ignored and excluded from the build context.

```powershell
docker compose config --quiet
docker compose build runner tests
docker compose up -d --wait dev-db
docker compose --profile dev run --rm runner alembic upgrade head
docker compose --profile dev run --rm runner alembic current
```

Migrations run explicitly, not on database startup. Repeating `upgrade head` is
safe. Development data persists in the project-specific `dev-data` named volume.
The optional host connection is bound only to `127.0.0.1`, on port `55432` by
default. Change `DEV_DB_PORT` in `.env` if occupied. Container connections use
`dev-db:5432` regardless of the host port.

## Isolated integration tests

```powershell
docker compose --profile test run --build --rm tests pytest -q
```

That command rebuilds the runner when source changes, then starts and health-checks
`test-db` even from a cold database. The
service has its own explicit database/role and a disposable tmpfs, with no host
port or development volume. The test runner receives `TEST_DATABASE_URL` only;
it never falls back to `DATABASE_URL`.

Before any test schema creation, migration or cleanup, the harness verifies the
exact test hostname, port, database and role, rejects URL query overrides, then
checks the connected database, role, PostgreSQL major version, resolved server
address and test-only `cluster_name`. The development cluster has a different
identity. A hostile override to `dev-db` is rejected before connecting.

Each integration test migrates a unique schema, loads fictional fixtures and
drops only that schema afterward. Ordinary SQL tests also roll back their
transaction. Transaction tests use independent connections to committed fixture
data, and deterministic transaction steps rather than sleeps. Downgrade tests
run only inside this verified disposable target. Never use downgrade as a
production recovery mechanism.

To repeat against freshly initialized test storage, remove **only** the test
container, then rerun. This preserves development data.

```powershell
docker compose --profile test stop test-db
docker compose --profile test rm -f test-db
docker compose --profile test run --build --rm tests pytest -q
```

Runtime/deadline tests assert Python 3.12, PostgreSQL 17, a 5-second connect
timeout, a 10-second statement timeout and a 3-second lock timeout. Migration
connections use the same deadlines. These are local defaults, not service SLAs.

## Schema and fixtures

`migrations/versions/0001_initial_schema.py` is the sole schema definition. It
contains manually authored raw SQL, named keys/checks, restrictive foreign-key
deletes and entry/circuit lookup indexes. SQLAlchemy is Alembic plumbing only.
Database credentials are passed as a URL object, never interpolated through INI.

- Integer identity IDs remain stable; seasons use a `SMALLINT` year key limited
  to the supported modern era, starting in 2014. Round numbers and positions
  also use `SMALLINT`, matching the ER diagram.
- Composite foreign keys prevent cross-season race/constructor links.
- Optional fields remain nullable, including multiple unassigned round numbers.
- Classification is `ranked`, `unranked` or `excluded`, with an explicit
  non-null positive position required only for ranked records.
- Points use finite unconstrained `NUMERIC`, including negative corrections and
  extra decimal places. Coordinates reject non-finite and out-of-range values.
- Publication timestamps agree with the stage, and post-sprint requires a sprint.
- `updated_at` defaults apply to insertion only. Writers must explicitly set it.

`tests/fixtures/synthetic.sql` uses stable keys and looked-up IDs. It covers two
seasons, reusable venue, rounds 1–4, a transfer, a one-round substitute and
returning regular, number changes, an inactive classified driver, and a sprint-only
classified driver without a GP entry. A comment identifies a DNS GP entrant;
the schema does not claim to store DNS or finishing results. A current photo is
independent of historical team membership. Fixture WCC totals deliberately differ
from sums of current drivers' WDC totals. Fixtures are loaded only by tests.

The suite proves failure rollback and atomic visibility for synthetic combined
WDC/WCC/metadata writes, including a consistent repeatable-read observer. Row
constraints cannot establish that an entire WDC or WCC dataset is complete.
Future writers must validate complete payloads and publish both tables plus race
metadata in one transaction. Production ingestion, freshness/replay rules and
source authenticity are not implemented by these tests.

The approved domain and later milestones are described in
[`docs/db-design-walkthrough.md`](docs/db-design-walkthrough.md) and
[`docs/implementation-plan.md`](docs/implementation-plan.md).

## Agent verification manual

Poteto mode and other coding agents should read
[verify-trackside-db](.agents/skills/verify-trackside-db/SKILL.md) and its
[feature map](.agents/skills/verify-trackside-db/features/README.md).
It documents owned verification instances, readiness checks, exact feature
commands, evidence capture, and cleanup. Verification evidence is retained in
`.artifacts/verification/` and excluded from Git and Docker build context.

## Shutdown

```powershell
docker compose --profile dev --profile test down
```

This removes project containers and the network while preserving the development
volume. Do not add `-v` unless you intentionally want to delete development data.
