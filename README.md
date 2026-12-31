# Trackside read API

Milestone 1 stores calendars, GP entry lineups and independently supplied WDC/WCC
snapshots in eight PostgreSQL tables. Milestone 2 adds production SQL queries and
native Python handlers. Milestone 3 exposes nine read-only FastAPI endpoints with
typed JSON responses. Python 3.12 runs in Docker with PostgreSQL 17; no host
Python installation is needed.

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

## Run the API (Milestone 3)

After the setup and explicit migration above:

```powershell
docker compose --profile dev up -d --build api
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/seasons'
```

The API is bound to `127.0.0.1:8000`. Interactive documentation is at
`http://127.0.0.1:8000/docs`; the generated contract is at
`http://127.0.0.1:8000/openapi.json`. The API uses the same explicit
`DATABASE_URL` as the migration runner and waits for a healthy development
database. Startup does not migrate or seed it. An empty seasons list is expected
until data is loaded.

| GET route | Selection |
|---|---|
| `/api/v1/seasons` | All stored seasons, newest first. |
| `/api/v1/standings/wdc` | Required `season`; optional `round`. |
| `/api/v1/standings/wcc` | Required `season`; optional `round`. |
| `/api/v1/races` | Required `season`. |
| `/api/v1/races/next` | Required `season`. |
| `/api/v1/constructors` | Required `season`. |
| `/api/v1/constructors/{constructor_id}/drivers` | Required `season`; optional `round`. |
| `/api/v1/drivers` | Required `season`. |
| `/api/v1/drivers/{driver_id}/entries` | Required `season`. |

All successful responses contain `status`, `selection`, `publication`, and
`data`. Omitting `round` selects the latest published official round, including
for constructor lineups. An explicit unpublished round never falls back.
Seasons are limited to 2014–32767, rounds to 1–32767, and IDs to 1–2147483647.

- **200:** `status="available"`, or `status="not_published"` with `data=[]`
  for known unpublished standings/lineups. Known empty collections are available;
  no next-race candidate has `data=null`.
- **404:** `{"error":{"code":"season_not_found"}}`, with analogous
  `round_not_found`, `driver_not_found`, and `constructor_not_found` codes.
- **422:** FastAPI's standard validation `detail` for missing or malformed inputs.
- **503:** `{"error":{"code":"database_unavailable"}}` for database connection
  failures and query cancellation. SQL programming failures remain server errors.

Points and populated NUMERIC coordinates are decimal strings. Points preserve
their exact finite value, including negative corrections, without fixed-scale
rounding. Dates are timezone-aware ISO 8601 strings; unknown values remain JSON
null. Each synchronous request uses the existing handler-owned read snapshot and
closes its connection before serialization. There is no startup connection pool
or automatic migration.

```powershell
docker compose --profile test run --build --rm tests pytest -v tests/test_api.py
```

These tests drive the actual ASGI application through HTTP requests with real,
isolated PostgreSQL connections. They verify all routes, generated OpenAPI,
serialization, validation, sanitized connection/query failures, and connection
cleanup. They do not require a running development API.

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
deletes and entry/circuit lookup indexes. SQLAlchemy supplies migration execution
and URL parsing, not application ORM queries.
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

## Production reads (Milestone 2)

`src/trackside/handlers.py` is the native read entry point. Each call opens one
connection and one repeatable-read, read-only transaction through `db.py`.
`dao.py` uses parameterized SQL on that supplied connection. It never opens or
commits its own connection, and does not perform one query per driver.

| Handler | Selection |
|---|---|
| `list_seasons()` | All stored seasons, newest first. |
| `get_wdc(season, round=None)` | Official driver standings; explicit round or highest published official round. |
| `get_wcc(season, round=None)` | Independent official constructor standings with the same selection rules. |
| `list_constructors(season)` | Season-specific team identities and branding. |
| `get_constructor_drivers(season, constructor_id, round=None)` | Published GP entries, defaulting to the standings round. |
| `list_drivers(season)` | Drivers referenced by published standings or GP entries, including inactive classified drivers. |
| `get_driver_entries(season, driver_id)` | Published GP entry history in that season. |
| `get_calendar(season)` | All races, including cancellations and unknown times. |
| `get_next_race(season)` | Known-time event retained until completed plus post-race standings; no candidate returns `None`. |

Handlers return dictionaries with `status`, `selection`, `publication`, and `data`.
Standings/lineups that are not published return `status='not_published'` with an
empty list. Existing empty collections are `available`. Unknown resources raise
`handlers.ResourceNotFound` with a resource-specific `code`; malformed selections
raise `ValueError`. Database errors propagate rather than becoming empty success.
Season and round bounds match `SMALLINT`; IDs match PostgreSQL `INTEGER`.

Points stay `Decimal`, timestamps stay timezone-aware `datetime`, and absent
values are `None`. `schemas.py` handles JSON serialization, `routes.py` declares
the HTTP inputs/responses, and `main.py` maps errors for Milestone 3.
WDC entries keep `represented_team`/`represented_number` separate from
`display_team`/`display_number`/`display_source`. An unknown lineup never exposes
its provisional rows. Fallback uses only earlier published entries in the same
season; current driver photos remain independent of historical team membership.

To exercise the actual handlers against guarded synthetic storage:

```powershell
docker compose --profile test run --build --rm tests pytest -v tests/test_queries.py tests/test_read_connection.py tests/test_transactions.py
```

Development tables are not automatically seeded. To inspect stored seasons in
your already migrated development database:

```powershell
docker compose --profile dev run --rm runner python -c "from trackside.handlers import list_seasons; print(list_seasons())"
```

An empty `data` list is expected until seasons are loaded. Runtime tests use real
application connections to the verified per-test schema through standard
PostgreSQL URL options; the destructive-test target guard is unchanged.

The approved domain and milestone delivery records are described in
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
