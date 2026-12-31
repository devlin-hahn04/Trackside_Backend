---
name: verify-trackside-db
description: Verify Trackside's PostgreSQL foundation, production read queries, and read-only HTTP API through Docker Compose, Alembic, native handlers, and real PostgreSQL integration tests. Use after schema, migration, query, handler, API, fixture, environment, or test changes and when Poteto mode needs the project's testing manual.
---

# Verify Trackside database

Read [the feature index](features/README.md) before choosing checks. This skill
covers the implemented Milestone 1 database, Milestone 2 read surface, and
Milestone 3 read-only FastAPI surface. The harness is Docker Compose, Alembic,
psql, and Pytest, with FastAPI TestClient driving the actual ASGI application.
There is no browser UI. Do not add a wrapper framework or weaken the test-target guard.

Run from the repository root in Windows PowerShell 5.1 with Docker Desktop's
Linux engine running. No host Python is required. The normal development
instructions are in [README.md](../../../README.md).

## Launch

1. Run `docker version` and `docker compose config --quiet`. Stop on failure.
   Compose requires `DEV_DB_PASSWORD` even for the test profile because it
   interpolates the whole file. If configuration is missing, report the
   prerequisite and follow `.env.example`; do not rewrite the user's credentials.
   Never capture unrestricted `docker compose config`, which can print secrets.
2. Allocate an owned verification project and host evidence directory:

   ```powershell
   $runId = [guid]::NewGuid().ToString('N').Substring(0, 12)
   $project = "trackside-verify-$runId"
   $evidence = Join-Path (Get-Location).Path ".artifacts\verification\$runId"
   ```

   Use the agent's file tool to create `$evidence/commands.md`, recording the
   concrete run ID, project, evidence path, and checkout identity before launch.
   Use file tools for evidence edits too. If shell calls do not share a session,
   restore these exact variable values in each call. Do not generate a new run ID
   for an already-started run.
3. Check the project name is unused:

   ```powershell
   docker compose -p $project --profile test ps --all --quiet
   ```

   Require exit 0 and no container IDs. A collision is not permission to reuse or
   tear down an existing project; allocate a different name instead.
4. Build and start only the test database:

   ```powershell
   docker compose -p $project --profile test build tests
   if ($LASTEXITCODE -ne 0) { throw 'Verification image build failed' }
   docker compose -p $project --profile test run --rm --no-deps tests python --version
   if ($LASTEXITCODE -ne 0) { throw 'Verification Python runtime failed' }
   docker compose -p $project --profile test up -d --wait test-db
   if ($LASTEXITCODE -ne 0) { throw 'Verification database startup failed' }
   ```

5. Check its identity before any migration:

   ```powershell
   docker compose -p $project --profile test exec -T test-db psql -U trackside_test -d trackside_test -v ON_ERROR_STOP=1 -c "SELECT current_database(), current_user, current_setting('cluster_name'), current_setting('server_version_num')::integer / 10000 AS major_version;"
   if ($LASTEXITCODE -ne 0) { throw 'Verification identity check failed' }
   ```

   Require database/role `trackside_test`, cluster `trackside-isolated-test`, and
   major version 17. Run commands only against this owned project. The test DB has
   tmpfs storage and no host port; do not start `dev-db` or mount `dev-data`.
6. Exercise the actual migration CLI against this empty test instance:

   ```powershell
   docker compose -p $project --profile test run --rm --no-deps -e DATABASE_URL=postgresql://trackside_test:isolated-test-only@test-db:5432/trackside_test tests alembic upgrade head
   if ($LASTEXITCODE -ne 0) { throw 'Verification migration failed' }
   ```

   This URL is the checked-in disposable-test credential, not the user's secret.
   Do not substitute `DATABASE_URL` from development. Healthy alone does not mean
   ready: require the Doctor checks below after migration. Fixture rows are
   deliberately loaded by each test into its own schema, not into public or dev.

On any failed iteration, save its error and perform this run's Cleanup before
trying a new project. Do not strand failed attempts.

## Doctor

Run these read-only checks after Launch and whenever the instance looks wrong:

```powershell
docker compose -p $project --profile test ps --all --format json
$container = docker compose -p $project --profile test ps --quiet test-db
docker inspect --format '{{json .HostConfig.Tmpfs}}' $container
docker compose -p $project --profile test exec -T test-db psql -U trackside_test -d trackside_test -v ON_ERROR_STOP=1 -c "SELECT current_database(), current_user, current_setting('cluster_name'), current_setting('server_version_num')::integer / 10000 AS major_version; SELECT version_num FROM alembic_version; SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename;"
```

Require successful exit codes, the owned project's healthy `test-db` container
with no published host port, the expected test identity, revision
`0001`, and the eight domain tables plus `alembic_version`. The domain tables are
`season`, `driver`, `season_constructor`, `circuit`, `race`, `round_lineup`,
`driver_standings`, and `constructor_standings`.

Require tmpfs at `/var/lib/postgresql/data`. An exposed `5432/tcp` or
`PublishedPort: 0` is not a host binding; a nonzero published host port is wrong
for this test instance. Inspect only the named metadata fields, never container
environment values.

Fresh images come from Launch's build. If source changed since that build, rebuild
before claiming proof. Do not infer the current source from an old image tag.
Launch's runtime check must report Python 3.12; the integration runtime case also
asserts that version.
When new migrations are added, update the revision expectation from the actual
revision files and feature map, not by accepting arbitrary doctor output.

## Drive

Use exact feature commands from the index. A focused command is useful during a
fix, but does not replace the full suite for final database/read-layer verification:

```powershell
if (-not (Test-Path -LiteralPath $evidence)) { throw 'Evidence directory is missing' }
docker compose -p $project --profile test run --rm --no-deps --volume "${evidence}:/evidence" tests pytest -v --junitxml=/evidence/pytest.xml
if ($LASTEXITCODE -ne 0) { throw 'Trackside database verification failed' }
```

Require all collected tests to pass. M1 delivered 135 tests, M1+M2 delivered 194,
and M1–M3 delivered 236, including 42 API cases. These are historical baselines,
not fixed success gates. Unexpected skips, zero collected
tests, or a failed target guard are not a pass.

`tests/conftest.py` checks the URL and connected database/role/cluster/version/
address before test schema creation or cleanup. Each storage test migrates and
seeds a unique schema. Failed SQL cases use savepoints; transaction scenarios use
independent connections. Do not override these boundaries for convenience.

For M2, the `read_target` fixture derives an application `DATABASE_URL` with a
generated schema search path only after the administrative test target is
verified. Production handlers open real connections into that schema. Do not
weaken the admin guard's query-option rejection or point handlers at development
to make a query test pass. `db.read_connection()` starts the read-only snapshot;
callers do not need a second `connection.transaction()` block.

For M3, `tests/test_api.py` sends requests through the real FastAPI app and those
guarded application connections. Run its focused recipe in
[HTTP API](features/http-api.md), then the full suite. Database/query tests alone
do not prove HTTP status codes, JSON types, or generated OpenAPI. The development
`api` service is not a verification target; do not start it or `dev-db` for tests.

After driving, inspect cleanup side effects before stopping PostgreSQL:

```powershell
docker compose -p $project --profile test exec -T test-db psql -U trackside_test -d trackside_test -v ON_ERROR_STOP=1 -c "SELECT count(*) AS remaining_test_schemas FROM pg_namespace WHERE nspname LIKE 'test_%'; SELECT version_num FROM public.alembic_version;"
if ($LASTEXITCODE -ne 0) { throw 'Verification side-effect inspection failed' }
```

Require zero temporary test schemas and the public migration still at `0001`.
Run only in the newly owned project, where no other test run can own a schema.

## Evidence

Keep evidence on the host at `.artifacts/verification/<concrete-run-id>/`:

- `commands.md`: concrete commands, relevant stdout/stderr, and exit codes for
  launch, doctor, chosen features, full suite, DB inspection, and cleanup.
- `pytest.xml`: actual Pytest JUnit output written through the evidence mount.
- `summary.json`: run/project, source identity, tested feature IDs, pass/fail,
  reported test count, cleanup result, evidence paths, and unverified scope.

Use file tools for the transcript and summary. Capture the action and resulting
state, not just “passed.” Never put private reasoning, real environment files,
development credentials, or unfiltered Docker environment inspection in them.
Record `git rev-parse HEAD` if available; for an unborn/uncommitted checkout,
record that fact and `git status --short` rather than inventing a commit ID.

Use the real CLI and PostgreSQL. Mocked connection identities test the refusal
boundary only; they are not database integration proof. Fixture joins and
synthetic write transactions prove storage behavior. M2 tests also call the real
DAO and handlers and interleave real writers with handler reads. M3 API tests
prove HTTP/JSON and OpenAPI behavior against the real app and PostgreSQL. They
inject a real statement timeout and connection refusal to check sanitized 503
responses and cleanup. These checks do not prove race results/DNS participation,
external source completeness, ingestion freshness, or authentication.
`test_representative_plans` records full JSON EXPLAIN trees for the actual WDC,
WCC, and next-race SQL in JUnit properties. Treat plans as diagnostics, not
benchmarks or additional behavioral coverage; do not assert exact planner nodes.

Observe isolation, do not trust its name: the owned project's service list must
not contain `dev-db`, test schemas must be gone, and cleanup must leave no owned
containers. Do not describe this as a dry run; it creates images/containers,
migrates disposable PostgreSQL, and writes local evidence. Builds can fetch
images and packages. Evidence is ignored by Git and excluded from Docker context.

## Cleanup

Always run cleanup for the concrete project created by this run, including after
a failed launch/drive. Do not substitute the default project or run global prune.

```powershell
docker compose -p $project --profile test down --remove-orphans
if ($LASTEXITCODE -ne 0) { throw 'Owned verification cleanup failed' }
docker compose -p $project --profile test ps --all --quiet
if ($LASTEXITCODE -ne 0) { throw 'Cleanup inspection failed' }
```

Require no remaining container IDs. No `--volumes` is needed because test storage
is tmpfs. Development containers/volumes are never teardown targets. Docker build
cache and images can remain; do not prune shared caches.

Use the file tool to confirm `commands.md`, `pytest.xml`, and `summary.json` still
exist after cleanup, then record that fact. Never delete the evidence directory.
A failed cleanup or missing proof must appear in the result, not be hidden by a
successful test count.

## Helpers

No custom helper script is shipped. Reuse the existing Compose services, Alembic
CLI, Pytest fixtures, and exact PowerShell commands above. Read the feature files
for focused invocations. Maintain this map with `/maintain-verification-skill`
when the schema or later application surfaces change.
