# Read-only HTTP API

An API consumer selects a season or historical round and receives the existing
read envelope through one of nine `/api/v1` GET routes.

## Sub-features

- `routes` — seasons, WDC/WCC, constructors and their GP drivers, drivers and
  their GP entries, calendar, and next race use the actual handlers.
- `selection` — required season, optional supported round, bounded path IDs,
  explicit unpublished metadata, no silent fallback, known empty collections,
  and null next-race candidate.
- `wire-contract` — decimal strings preserve finite NUMERIC values beyond float
  precision, including negative corrections. Unknown values remain null;
  timestamps are timezone-aware. Ranked/unranked/excluded agree with PostgreSQL.
- `errors` — resource-specific 404, invalid-input 422 before database acquisition,
  sanitized connection/query-failure 503, and SQL programming-error 500.
- `lifecycle` — real connections close after success, missing resource, query
  cancellation, and programming error. A later request still succeeds.
- `openapi` — only the nine GET paths, requiredness/bounds, declared error
  responses, decimal-string fields, classification labels, and nullable fields.

## How to get to it (user POV)

- Follow README's explicit migration and development API startup instructions.
  The API is at `http://127.0.0.1:8000`; `/docs` and `/openapi.json` describe it.
- For verification, use the isolated test project instead. The TestClient sends
  HTTP requests directly to `trackside.main.app`; real application connections
  use the guarded `read_target` schema. No development server or browser is needed.

## Driving it with Docker Compose and Pytest

Preconditions: complete Launch/Doctor in SKILL.md. Build from the current source;
the image includes FastAPI, Pydantic, Uvicorn, and test-only HTTPX.

```powershell
docker compose -p $project --profile test run --rm --no-deps --volume "${evidence}:/evidence" tests pytest -v tests/test_api.py --junitxml=/evidence/api.xml
if ($LASTEXITCODE -ne 0) { throw 'HTTP API verification failed' }
```

Require every case to pass and retain the actual JUnit output. M3 delivered 42
API cases; this is a baseline, not a fixed test-count gate. Then run the full
suite from SKILL.md.

- Observe historical Red versus current Blue for Aero with the same latest
  photo. Cedar has a labelled earlier-entry fallback, while Echo has no GP team.
- Request 2027 without a round and an explicit pending 2026 round 4. The tests
  assert different selection metadata with the same normal unpublished state.
  The provisional 2027 lineup stays hidden even when round 1 is requested.
- Persist arbitrary-precision positive WDC and negative WCC values in PostgreSQL,
  then compare the exact HTTP strings and normalized classification labels.
- The cancellation case uses a DAO seam to issue `SET LOCAL statement_timeout`
  and `SELECT pg_sleep(1)` on a real connection. PostgreSQL cancels the query;
  the endpoint must return 503, close that connection, and serve a later request.
- The refusal case changes only the verified test host's port to 1. It does not
  redirect to development or weaken the destructive-target guard.

## Gotchas

- A TestClient backed by fake handlers/database rows is not API/PostgreSQL proof.
  The patched seams here observe real connections or execute real failing SQL.
- Keep standard 422 validation details separate from application error envelopes.
- Do not catch arbitrary exceptions as database-unavailable or invent empty data.
- These checks prove headless ASGI/PostgreSQL behavior. They do not establish
  browser/frontend integration, external data accuracy, ingestion, or deployment.
