# Trackside-API implementation plan and engineering review

Status: MILESTONES 1–3 IMPLEMENTED AND VERIFIED. T1–T6 are complete. The engineering-review baseline below predates implementation; delivery records document the actual checks. Its historical gstack logging failure is separate from the working application toolchain.
Date: 2026-12-28
Branch: main (no commits yet)
Review target: `docs/db-design-walkthrough.md` and the architecture agreed in this conversation.
Report destination: `docs/implementation-plan.md`. Source-walkthrough citations in findings/decision records refer to the review-start text, before its final synchronization to accepted decisions; implementation-plan citations refer to this document.

## Source design and binding decisions

The source design remains in [the database walkthrough](db-design-walkthrough.md). This implementation document supplements it rather than replacing its beginner-facing explanations.

- Eight domain tables: season, driver, season_constructor, circuit, race, round_lineup, driver_standings, constructor_standings.
- Selected seasons from 2014 onward; requests select a season explicitly.
- GP entrants, including DNS, define the lineup; no separate sprint entries or race finishing results.
- Stable driver and race IDs; constructors belong to seasons; composite foreign keys enforce same-season relationships.
- Latest driver photos, historical GP entry relationships, same-season earlier-entry display fallback.
- Three entry states: entered, not_entered, unknown. A complete published lineup is needed to infer absence.
- Ranked and explicitly unranked/excluded championship records are preserved.
- Independent complete-lineup publication and combined WDC/WCC publication.
- One latest accepted official standings snapshot per round; no revision-history UI or point calculations.
- Retain revised/cancelled calendar events; round and schedule fields can be unknown as documented.
- Keep the current Grand Prix in the next-race slot until completion and post-race standings publication; skip cancelled events.
- Real PostgreSQL tests, raw parameterized SQL, restrictive historical deletion behavior.
- Production ingestion freshness, completeness/replay policy, scraper integration, and cloud deployment stay deferred.

## What existed at review start

- `docs/db-design-walkthrough.md`: approved domain behavior, fields, constraints, and validation goals.
- `docs/db-er-diagram.png`: user-supplied ER illustration; the walkthrough is authoritative if image labels lag.
- No source package, dependency manifest, migrations, executable tests, or committed implementation exists.
- There are no application callers or legacy SQL to migrate in this repository. The scraper and frontend are not present and their contracts are unverified.

## Scope Challenge

Scope accepted as-is: plan the whole local foundation and read API, implemented in sequential milestones. Do not build features during this review.

Feature answers: preserve the previously agreed foundation, query, and read-API sequence; production ingestion and cloud integration remain deferred by prior user instruction.

Structure answer D1: **Smaller arrangement (recommended)**, selected by the user in this engineering review. Use flat layer modules initially; split a layer by domain only when implemented code warrants it. No service/repository base classes.

Estimates at D1 were approximately 35 files for per-resource layer packages versus 26 for flat layers, zero custom service classes in either. These are arrangement estimates, not measured repository counts or delivery commitments; final files depend on test grouping.

Remedies not decided by D1 were resolved by D2–D5 below, or are necessary implementation/proof of the previously approved atomic-publication contract. Structure approval alone did not approve unrelated behavioral remedies.

## Proposed architecture

```text
HTTP request
  -> routes.py       HTTP parameters and declared response schemas
  -> handlers.py     selection rules, orchestration, transaction ownership
  -> dao.py          parameterized SQL on the supplied connection
  -> PostgreSQL 17   constraints, snapshots, durable relationships

main.py              application creation and resource lifetime
config.py            required environment configuration
db.py                connection acquisition and transaction configuration
schemas.py           Pydantic request/response types
```

Proposed stack: Python 3.12, FastAPI, Pydantic, Psycopg 3, Alembic, Docker Compose, and Pytest. Alembic may depend on SQLAlchemy for migration execution; application queries remain raw SQL and no ORM models are introduced.

Migration revisions are the sole schema source of truth. Do not maintain a second hand-synchronized CREATE TABLE script. All paths below are future paths, not existing interfaces.

## Milestones

### M1 — Database foundation (complete)

Define local development/test database separation, environment examples, a manually authored initial Alembic revision, synthetic data, and PostgreSQL constraint/invariant tests. No frontend or scraper dependencies.

### M2 — Verified read queries (complete)

Implement SQL for explicit-season selection, latest and historical WDC/WCC, GP entry/fallback display, constructor lineups, calendar, and next-race selection. Test against synthetic PostgreSQL records before HTTP wiring.

### M3 — Read-only FastAPI surface (complete)

Expose the verified queries through the agreed flat Router–Handler–DAO structure. Define explicit JSON envelopes, error behavior, database lifetime, and headless API/PostgreSQL integration tests. Exact contracts are reviewed below before being marked final.

### Later — Production ingestion and deployment

Design protected complete-snapshot ingestion only after source freshness, completeness, identity mapping, and correction authorization are understood. AWS, frontend integration, and migration of existing Supabase data are separate work.

## Decision ledger

### R1: Untimed postponed events in the next-race slot

Finding: A1, INFORMATIONAL, confidence 10/10, reviewer: native engineering review.
Source: `docs/db-design-walkthrough.md:315`: "The exact selection treatment for an untimed postponed event will be finalized with the calendar query."
Plan baseline: retain the ongoing GP until completion plus post-race publication (user's final grill-me answer); handling of untimed postponed events is explicitly undecided.
Runtime evidence: no query or application exists; behavior is unverified.

Comparison grid:

| Choice | Current | A | B |
|---|---|---|---|
| Untimed postponed event | Undecided | Retained in calendar, excluded from next-race slot until rescheduled | Retained in calendar and allowed to hold the slot by assigned round |
| Known ongoing event | Retain until completed plus post_race | Unchanged | Unchanged |
| Cancelled event | Skip | Unchanged | Unchanged |
| Standings/lineup publication | Independent, as approved | Unchanged | Unchanged |
| Cost | Query not implemented | Small predicate plus postponed-event fixtures | Round-priority selection plus fixtures; can hide later timed events |

Question D2:
D2 — What should happen when a race is postponed with no confirmed replacement time?

Project: Trackside-API next-race selection; docs/db-design-walkthrough.md:315 explicitly leaves this undecided.

ELI10: An event with no new date could stay at the front of the calendar even while another Grand Prix is about to happen.

Stakes: letting the untimed postponed event hold the slot can hide the next scheduled Grand Prix indefinitely. Excluding it from that slot means users see it in the calendar rather than as the featured next event.

Recommendation: A, keep it in the calendar but exclude it from the next-race slot until it has been rescheduled. This prevents the concrete blockage above and does not alter your rule for a known ongoing Grand Prix awaiting post-race standings.

Pros / cons: A keeps the featured event actionable but does not feature the untimed postponement; B preserves assigned-round priority but may obscure later scheduled races. Both require a small query branch and PostgreSQL fixtures; neither adds a table or service. Completeness is equal; the options differ in product behavior.

Net: choose how the featured slot treats an unknown postponement; calendar visibility and already-approved completion rules stay unchanged.

Header: D2 — Untimed postponements
Options:
A) Calendar only (recommended)
Keep untimed postponed events in the calendar, exclude them from the next-race slot until rescheduled, and test that a later timed GP can be featured. Small query/test effort; prevents indefinite blockage.
B) Keep round priority
Let an untimed postponed event with an assigned round hold the next-race slot ahead of later events. Small selection/test effort; preserves round priority but may hide the next timed GP until rescheduling or cancellation.

State: approved
Actual answer: D2 — user selected "Calendar only (recommended)".
Accepted scope: retain untimed postponed events in the calendar, exclude them from the next-race slot until rescheduled, and verify later timed events remain selectable. Preserve known ongoing-event retention and cancelled-event skipping.
History: none

### R2: HTTP response for existing but unpublished standings

Finding: A2, INFORMATIONAL, confidence 10/10, reviewer: native engineering review.
Source: `docs/db-design-walkthrough.md:286`: "Distinguish an existing season with unpublished standings from a season that does not exist."
Plan baseline: explicit season; no silent fallback; unpublished standings must be distinguishable from an unknown season. HTTP status/envelope is undecided.
Runtime evidence: no API implementation or frontend callers are present.

Comparison grid:

| Choice | Current | A | B |
|---|---|---|---|
| Existing season/round, unpublished standings | Distinct state required; HTTP unspecified | HTTP 200, status=not_published, data=[] | HTTP 404, error code=standings_not_published |
| Published standings | Return requested season/round | Unchanged | Unchanged |
| Unknown season/round | Distinct from unpublished | HTTP 404, resource-specific error code | HTTP 404, different resource-specific error code |
| Explicit season/no fallback | Approved | Unchanged | Unchanged |
| Work and maintenance | No implementation | Small schema/route tests; empty state stays on success path | Small error/route tests; clients branch on error codes |

Question D3:
D3 — How should the read API represent standings that are not published yet?

Project: Trackside-API; docs/db-design-walkthrough.md:286 requires an unpublished season to be distinguishable from an unknown season.

ELI10: Selecting a real season before its first race is a normal empty state, not a failed lookup. We need to decide whether that is a successful response or a not-found error.

Stakes: a clear contract lets the frontend show the right message without guessing from an empty list or an HTTP failure.

Recommendation: A — HTTP 200 with status=not_published and data=[], retaining the requested season and round when specified. Unknown seasons or rounds return HTTP 404 with a different error code. Published standings return status=available and ordered data. No season or round fallback is introduced.

Pros / cons: A makes expected preseason states ordinary data and needs a small response envelope; B uses HTTP 404 and needs clients to distinguish unpublished from unknown using error codes. Both have small, similar implementation and testing effort. Completeness is equal; the options differ in API semantics.

Net: choose the unavailable-state contract; the database model and official standings behavior stay unchanged.

Header: D3 — Unpublished standings
Options:
A) Explicit empty state (recommended)
Return HTTP 200 with status=not_published, requested selection metadata, and data=[] for an existing unpublished selection; use HTTP 404 for unknown resources. Small envelope/tests; normal empty states remain on the success path.
B) Distinct not-found error
Return HTTP 404 with standings_not_published for an existing unpublished selection and different codes for unknown resources. Similar effort; clients must interpret error codes to show expected preseason states.

State: approved
Actual answer: D3 — user selected "Explicit empty state (recommended)".
Accepted scope: HTTP 200 with status=not_published and data=[] for existing unpublished selections, HTTP 200 with status=available for published selections, and distinct HTTP 404 errors for unknown season/round. Preserve explicit selection and no fallback.
History: none

### R3: Exact championship points on the JSON boundary

Finding: A3, INFORMATIONAL, confidence 9/10, reviewer: native engineering review.
Source: `docs/db-design-walkthrough.md:85`: "Championship points use exact decimal values."
Plan baseline: exact decimal database storage and no frontend points calculations are approved; JSON representation is undecided.
Runtime evidence: no response schemas or frontend callers exist here. PostgreSQL 17 documentation confirms unconstrained NUMERIC avoids scale coercion; JSON clients may parse JSON numbers as binary floating point.

Comparison grid:

| Choice | Current | A | B |
|---|---|---|---|
| JSON points | Undecided | Decimal string, e.g. "133.5" | JSON number, e.g. 133.5 |
| Database/Python points | Exact decimal | NUMERIC / Decimal, unchanged | NUMERIC / Decimal, unchanged |
| Official ordering/no frontend calculation | Approved | Unchanged | Unchanged |
| Wire precision | Undecided | Exact decimal value survives ordinary JSON parsing | Ordinary JS number parsing may lose precision |
| Work | No implementation | Pydantic Decimal serialization plus contract tests | Explicit numeric serialization plus representation tests; client precision caveat |

Question D4:
D4 — Should championship points be JSON strings or JSON numbers?

Project: Trackside-API points response contract; docs/db-design-walkthrough.md:85 requires exact decimal values.

ELI10: PostgreSQL and Python can preserve an exact decimal. A normal JavaScript JSON number is floating point. A string such as "133.5" preserves the value and can be rendered directly.

Stakes: the wire type becomes a frontend contract. Changing it later is a breaking API change, even though the database is unchanged.

Recommendation: A — return points as decimal strings. Keep NUMERIC in PostgreSQL and Decimal in Python, reject non-finite values, and do not impose a fixed decimal scale that rounds accepted points. Exact spelling/trailing zeros are not a separate contract; the exact numeric value is.

Pros / cons: A preserves decimal values through standard JSON parsing and fits a presentation-only frontend; B is conventional for numeric clients but cannot promise arbitrary decimal precision in JavaScript. Both need a small schema/contract test. Completeness is equal; these are different wire contracts.

Net: decide the JSON type now; database exactness and official standings ordering remain unchanged.

Header: D4 — Points JSON type
Options:
A) Decimal strings (recommended)
Return points as strings such as "133.5", backed by finite NUMERIC/Decimal values without fixed-scale rounding. Small schema/test effort; exact values survive ordinary JSON parsing and display directly.
B) JSON numbers
Return points as JSON numbers backed by finite NUMERIC/Decimal values without fixed-scale rounding. Small serializer/test effort; standard JavaScript clients may lose decimal precision after parsing.

State: approved
Actual answer: D4 — user selected "Decimal strings (recommended)".
Accepted scope: finite unconstrained NUMERIC in PostgreSQL, Decimal in Python, decimal strings in JSON, without fixed-scale rounding. Exact decimal value is preserved; trailing-zero formatting is not fixed.
History: none

### R4: Normalized championship classification vocabulary

Finding: A4, INFORMATIONAL, confidence 10/10, reviewer: native engineering review.
Source at review start: `docs/db-design-walkthrough.md:101`: "Official championship classification category; exact allowed values will be finalized before implementation." The walkthrough is synchronized to the accepted D5 resolution after this baseline was recorded.
Plan baseline: preserve ranked and explicitly unranked/excluded entries, with a required positive position only for ranked entries. Exact classification labels are pending.
Runtime evidence: no migration, importer, or public API currently exists.

Comparison grid:

| Choice | Current | A | B |
|---|---|---|---|
| Vocabulary | Undecided | ranked, unranked, excluded | ranked plus source-specific non-ranked labels |
| Position rules | Positive rank for ranked; empty for explicit others | Unchanged | Unchanged |
| Missing classification/rank | Never infer from missing data | Unchanged | Unchanged |
| GP disqualification vs championship exclusion | Separate meanings | Unchanged | Unchanged |
| Cost/maintenance | No implementation | Small TEXT CHECK and schema enum plus matching contract test | Smaller DB vocabulary constraint, but source labels leak into the client contract and need documented mappings later |
| Deferred ingestion | Deferred | Mapping evidence and importer stay deferred | Mapping evidence and importer stay deferred |

Question D5:
D5 — Lock the championship classification labels.

Project: Trackside-API standings schema; docs/db-design-walkthrough.md:101 leaves the allowed values unfinished.

ELI10: The database and API need consistent words for a ranked competitor, an explicitly unranked competitor, and someone excluded from the championship.

Stakes: accepting arbitrary source wording pushes source-specific rules into your frontend; normalizing requires a deliberate mapping when ingestion is built.

Recommendation: A — use ranked, unranked, and excluded as application codes in both standings tables. Enforce a positive non-null position for ranked, and a null position for unranked/excluded. Reject unknown categories rather than guessing; source-specific mapping remains part of later ingestion. Use TEXT with a CHECK rather than PostgreSQL ENUM so a future migration can extend the vocabulary simply.

Pros / cons: A gives the frontend a small stable contract and needs an explicit importer mapping later; B preserves source-specific labels directly but makes the public contract less predictable. Both keep all approved classification categories and require small schema tests. The options differ in contract design, not test depth.

Net: choose normalized application codes or source-specific labels; no new results model or ingestion implementation is included.

Header: D5 — Classification codes
Options:
A) Normalize three codes (recommended)
Use ranked, unranked, excluded with database position/status checks and an API enum. Small migration/contract-test effort; stable frontend contract, explicit source mapping later.
B) Preserve source labels
Keep ranked plus explicitly supplied non-ranked source labels, while enforcing the same rank/null rules. Small initial effort; future sources can add public labels and clients must handle them.

State: approved
Actual answer: D5 — user selected "Normalize three codes (recommended)".
Accepted scope: TEXT CHECK vocabulary ranked/unranked/excluded in both standings tables, matching API enum, positive non-null ranked position and null unranked/excluded position. No guessing unknown labels; source mapping remains deferred.
History: none

### Carried-forward implementation and proof

The following are mechanisms required to implement approved behavior, not new product policies:

- Handler-owned transactions and connection-scoped DAO functions implement the approved combined WDC/WCC publication boundary (`db-design-walkthrough.md:271`).
- A consistent per-response read snapshot preserves the approved distinction between a complete published lineup and unknown entry status (`db-design-walkthrough.md:233–239`).
- Schema, query, rollback, calendar, and API tests prove the already requested PostgreSQL behavior (`db-design-walkthrough.md:340–357`); no production ingestion guarantee is inferred from those tests.
- Database failures produce an error, not an invented empty championship. This preserves the approved difference between unavailable information and absent records.

Approval readiness: PASS for D1 structure, R1/D2 calendar behavior, R2/D3 unavailable responses, R3/D4 decimal representation, R4/D5 classifications, and the necessary implementation/proof of the previously approved contracts above. Deferred ingestion and cloud work are not approved implementation in this milestone sequence.

## 1. Architecture review

### Findings and dispositions

- **A1 — INFORMATIONAL, confidence 10/10:** untimed postponement selection was explicitly undecided (`db-design-walkthrough.md:315`). Accepted: D2, calendar only until rescheduled.
- **A2 — INFORMATIONAL, confidence 10/10:** the unavailable-versus-unknown HTTP contract was undefined (`db-design-walkthrough.md:286`). Accepted: D3, explicit HTTP 200 empty state versus HTTP 404 unknown resource.
- **A3 — INFORMATIONAL, confidence 9/10:** exact points lacked a JSON representation (`db-design-walkthrough.md:85`). Accepted: D4, finite unconstrained NUMERIC → Decimal → JSON decimal string.
- **A4 — INFORMATIONAL, confidence 10/10:** classification vocabulary was unfinished (`db-design-walkthrough.md:101`). Accepted: D5, ranked/unranked/excluded and position consistency checks.

These were specification gaps, not observed production bugs. No application currently exists.

### Two shapes considered

1. **Chosen: application orchestration with SQL-backed projection.** Handlers select the season/round and own the transaction; a small DAO surface returns joined and ordered records, including entry/fallback data. Routers declare HTTP inputs and Pydantic responses. The relationships stay behind a query rather than becoming a sequence of per-driver calls.
2. **Alternative: database views/functions return API-ready JSON.** This moves response shape and selection policy into database objects, leaving a very thin HTTP adapter. It was not selected because it couples API evolution to schema migrations and adds another public surface without a demonstrated need. No such objects are planned.

Use ordinary synchronous FastAPI route functions with synchronous Psycopg calls. Do not put blocking database calls inside async route functions. Open one connection for a handler operation and close it on every exit; no custom connection pool is needed for the initial local workload. Connection pooling can be evaluated with deployment measurements later.

### Transaction and publication boundaries

Configure Psycopg connections with autocommit enabled outside explicit transaction blocks. Set read characteristics while idle, then enter one explicit handler-owned transaction before issuing metadata or data queries. Never accidentally start an implicit transaction before configuring isolation.

For read endpoints, use a short **REPEATABLE READ, READ ONLY** transaction for the whole response. Resolve season/round, publication state, joined records, and fallback data in that snapshot. No database locks or transactions remain open while waiting on external services.

```text
Read request
  -> validate HTTP selection
     -> malformed: 422
  -> acquire connection / begin read snapshot
     -> connection or query unavailable: rollback/close; error, never empty success
  -> resolve requested season and optional round
     -> unknown: 404
     -> known but unpublished: 200 not_published
     -> published: select joined rows and stable official ordering
  -> validate/serialize response; close transaction and connection
```

The future writer boundary remains:

```text
validated complete WDC + WCC payload (source policy deferred)
  -> one write transaction
  -> lock target race row
  -> check permitted publication/correction policy under the lock
  -> replace target WDC rows + WCC rows + publication metadata
     -> any failure: rollback all three
     -> success: commit all three
```

M1/M2 transaction tests use synthetic SQL writers to prove visibility and rollback. They do not implement or certify future freshness, completeness, replay, authentication, or same-stage correction policy. Partial unpublished setup rows are not visible as published standings/entries. Complete-dataset validation cannot be guaranteed by foreign keys alone.

Different HTTP requests may observe different committed publications. This plan guarantees consistency within a response, not a cross-request snapshot spanning separate WDC and WCC fetches.

### Migration and schema decisions

- Use one manually authored Alembic initial revision with explicit DDL, named constraints, dependency-ordered creation, and restrictive foreign-key deletes. SQLAlchemy is migration infrastructure only, not an application ORM.
- Use integer identity primary keys where the design uses IDs; use the year itself for `season`.
- Use TEXT CHECKs for race status, publication stage, and classification codes. Do not introduce database ENUM types, assignment ranges, `btree_gist`, or generic audit tables.
- Keep both standings tables' classification contract aligned with the Pydantic enum through integration tests; migrations remain immutable rather than importing mutable runtime definitions.
- Use unconstrained NUMERIC for points, rejecting NaN and both infinities in the database and Python. Permit finite negative values and lower corrected totals; do not introduce an unapproved nonnegative-points rule.
- Preserve all required/nullable columns and composite keys from the walkthrough. PostgreSQL default unique semantics permit multiple null round numbers. The season components of composite foreign keys are NOT NULL.
- Enforce `ranked` with a non-null positive position; `unranked`/`excluded` with null position. Write checks with explicit IS NULL/IS NOT NULL tests so SQL's unknown/null truth value cannot bypass them.
- Publication stage `pending` corresponds to no standings publication timestamp; a published stage requires a timestamp. `post_sprint` requires `has_sprint=true`. These row checks do not claim to validate complete child datasets.
- `updated_at` defaults cover insertion only; every update path must explicitly set it. Avoid a new trigger framework.
- Apply migrations explicitly; do not run them in every API worker startup. Test upgrade from an empty isolated database and transactional failure recovery. Any downgrade removing tables is destructive and runs only on a disposable test database; it is not a production data-recovery strategy.

### Read API contract

All season-scoped routes require `season`; `round` is optional only where a latest published selection is defined. No silent prior-season or prior-round fallback for an explicit request. JSON dates are timezone-aware ISO 8601 values; unknown fields are JSON null, not invented text values.

| Route | Selection/behavior |
|---|---|
| `GET /api/v1/seasons` | Available stored seasons, ordered newest first. |
| `GET /api/v1/standings/wdc` | Required season; optional round; joined driver/display data and official ordering. |
| `GET /api/v1/standings/wcc` | Same selection, independent official constructor totals. |
| `GET /api/v1/races` | Required season; retained cancellations and untimed events included. |
| `GET /api/v1/races/next` | Required season; current event retained until completed plus post_race; cancelled and untimed postponed events skipped. |
| `GET /api/v1/constructors` | Required season; season-specific identities/branding. |
| `GET /api/v1/constructors/{id}/drivers` | Required season; optional round defaulting to standings round; complete-lineup publication state, no silent substitute round. |
| `GET /api/v1/drivers` | Required season; identities referenced by that season's published standings or GP entries, including inactive classified drivers. |
| `GET /api/v1/drivers/{id}/entries` | Required season; published GP entry history, not employment assignments or session results. |

Standings envelope:

```text
status: available | not_published
selection: { season, round, race_id }
publication: { standings_stage, standings_updated_at, lineup_published_at }
data: [ordered championship records]
```

Before any standings publication, omitted-round selection has null round/race metadata and data=[]. An explicitly selected existing unpublished round keeps its known race metadata. Unknown season/round/identity is HTTP 404 with a resource-specific error code; malformed or missing required parameters are HTTP 422. Known empty collections are HTTP 200. An existing season with no next-race candidate returns HTTP 200 with data=null, not a fabricated event.

Declare `/races/next` before parameterized race-ID routes if such routes are added. Constructor lookup validates the requested season, not just the global integer ID. The API never exposes partial unpublished entry rows. No public write or ingestion endpoint is added in M3.

### Calendar and display selection

- A published current-round entry gives `entry_status=entered` and its historical team/number.
- A published complete lineup with no entry gives `not_entered`; no complete lineup gives `unknown`.
- Missing usable entry data triggers the latest earlier published GP-entry fallback in the same season, ordered by official round. No future or cross-season fallback. A race without an assigned round cannot establish that earlier-round relationship; return empty fallback rather than guess.
- Latest standings choose the highest non-null published official round in the selected season, not the row most recently corrected.
- For next-race selection, known-time eligible events are ordered by scheduled start and stable race ID. Exclude cancelled, postponed-without-rescheduled-time, and completed-plus-post_race events. Passing a start timestamp alone does not remove an event. Untimed unstarted calendar events remain calendar-only until scheduled; do not guess their placement from insertion order.
- Rescheduling updates the same event's time and status transactionally. Round swaps must avoid transient uniqueness conflicts, for example by clearing affected nullable rounds inside the transaction before assigning revised unique rounds.

### Architecture red-flag screen

| Concern | Disposition |
|---|---|
| Shallow/pass-through layers | Handlers own selection, state, transaction, and response assembly; do not create forwarding functions just to fill a layer. |
| Information leakage | DAO owns SQL representation; routes do not join entities or manipulate connections. |
| Temporal decomposition | No load/transform/save service chain; modules follow stable responsibilities. |
| Split ownership/two write paths | No M3 production writer. Future combined publication has one owner and connection. |
| Importable internals | Keep a small package surface; tests exercise handlers/SQL/API contracts rather than requiring new public hooks. |
| Hand-synchronized lists | Enums/checks are storage and wire contracts; add agreement tests, not runtime imports into old migrations. |

## 2. Code quality review

No additional issues found beyond the architecture decisions above. There is no implementation to audit for existing defects or duplicated first-party callers.

- Keep the selected flat `src/trackside/` modules and ordinary functions. Do not create base DAO/service classes, an abstract unit of work, dependency-injection container, or a generic repository.
- Pass one Psycopg connection to DAO functions. Place fixed SQL with its owning DAO query; bind data values using Psycopg parameters. Do not interpolate user values or accept raw sort/SQL fragments from requests.
- Return joined/order-ready records from SQL; handlers apply selection and response-state rules. Never query the database once per driver to resolve team/photo data.
- Use Pydantic at HTTP boundaries; use Decimal and explicit nulls internally. Do not convert exact points to float while assembling responses.
- Classify expected missing resources and database availability separately. Database operational failures are errors, not no-data responses; unexpected programming errors remain server errors. Logs must not include credentials or full connection URLs.
- Store development/test configuration separately. Environment examples contain placeholders; real environment files and credentials are ignored by Git.
- Keep SQL and migration errors visible during local development; rollback and close on exceptions. Do not swallow errors to keep the UI looking populated.

Dispositions: no extractions or code-quality remedies pending. Necessary error handling is part of the approved valid/unavailable data distinction.

## 3. Test review

No installed test framework or executable tests were detected. Pytest is the user's selected framework; PostgreSQL 17 is the required integration target. No SQLite substitute or mocked database proves the storage contract.

### Planned branch and user-flow coverage

```text
CODE / STORAGE PATHS [all proposed, not implemented]       USER FLOWS
[GAP] F1: bootstrap + migration + constraints               Start fresh local DB safely
  |- valid schema / nulls / keys / classifications           -> migrate, seed, query
  |- reject cross-season links / duplicate numbers
  `- refuse unsafe test target / failed migration rollback
[GAP] F2: WDC selection + joined driver display              Select season or historical round
  |- available / unpublished / unknown                       -> ranked table or explicit state
  |- current entry / no entry / unknown lineup
  `- earlier fallback / none / no future-season leak
[GAP] F3: WCC + constructor entry lists                     Inspect team totals and GP entrants
  |- official totals independent of current drivers          -> inactive contributors not erased
  `- lineup matches standings round / explicit future race
[GAP] F4: calendar + next-race selection                    Browse calendar / featured GP
  |- cancellation / renumbering / unassigned round            -> no duplicate/moved race identity
  |- ongoing / completed-awaiting / published-complete
  `- untimed postponement / rescheduled / no candidate
[GAP] F5: transaction and read snapshot                    Refresh during synthetic publication
  |- commit both tables + stage / failure rollback            -> old or new consistent response
  `- independent reader/writer connections; no sleep races
[GAP] F6: HTTP + JSON + connection lifecycle [->E2E]        API consumer sends real requests
  |- 200 available/not_published / 404 / 422                   -> deterministic envelopes and errors
  |- decimal strings / explicit nulls / status labels
  `- operational DB error / rollback / closed connection
```

Legend: `[GAP]` means future behavior has no current executable coverage. `[->E2E]` means headless API-to-real-PostgreSQL integration, not browser automation. There are six uncovered test families; this is not a claimed measurement of executable branch coverage. No runtime LLM or browser UI exists in scope.

### Test implementation map

| Family | Future file | Required assertions |
|---|---|---|
| F1 | `tests/test_schema.py` | Empty-DB migration, constraints, classification/null consistency, finite decimals, FK delete protection, safe test target, nullable rounds, transactional renumbering. |
| F2 | `tests/test_queries.py` | Latest/historical WDC, official ordering, transfers/substitutes/DNS, inactive/sprint-only rows, unknown versus absent entries, latest photo plus historical team, bounded fallback. |
| F3 | `tests/test_queries.py` | WCC independently sourced totals including penalties; constructor season validation; default and explicitly selected entry lists. |
| F4 | `tests/test_queries.py` | Revised calendar and all next-race branches, including completed event held until publication and untimed postponement skipped. |
| F5 | `tests/test_transactions.py` | Failure after WDC change cannot commit partial WCC/stage; independent readers see committed old/new data; multi-query response snapshot remains consistent while a synthetic writer commits; timestamp changes and lower corrections. |
| F6 | `tests/test_api.py` | Parameter validation, agreed HTTP states, actual route ordering, Decimal JSON type, nulls, status/order, database errors not empty success, connection cleanup. |

Use table-driven cases and shared synthetic fixtures. Concurrency tests synchronize explicit transaction/connection steps, not guessed sleeps. A failed constraint test uses a savepoint or rollback before reusing the connection.

### Critical-path value cards

- **F1:** Value: protects=storage invariants and isolated migration; fails_when=FK/check/unique constraint or test-target guard is missing; why_new=no current tests; seam=none; no_claim=production backup recovery.
- **F2:** Value: protects=historical WDC and truthful entry display; fails_when=inner join drops inactive drivers or fallback uses future data; why_new=no query implementation/tests; seam=none; no_claim=external source accuracy.
- **F3:** Value: protects=independent WCC and round-matched team lists; fails_when=current WDC totals are summed or future entries leak; why_new=no query implementation/tests; seam=none; no_claim=source completeness.
- **F4:** Value: protects=stable calendar identity and agreed featured-GP rules; fails_when=completion alone advances slot or postponement blocks it; why_new=no calendar tests; seam=none; no_claim=live race-status accuracy.
- **F5:** Value: protects=atomic visibility and per-response snapshot; fails_when=DAO commits alone or reads mix committed versions; why_new=no transaction tests; seam=none; no_claim=ingestion freshness/replay safety.
- **F6:** Value: protects=HTTP/JSON contracts against real PostgreSQL; fails_when=errors become empty success or points become float; why_new=no API/tests; seam=none; no_claim=Netlify/browser/AWS integration.

Tests to retire: none. Regression baseline: the approved design, not an existing running API. No executable tests or acceptance suites are created during this review.

Dispositions: all six test families are necessary proof of previously requested behavior; no additional test-depth or framework choice is pending.

## 4. Performance review

No additional issues found in existing code because no code exists. Traffic, latency, database size, and host capacity are unmeasured; no throughput or performance promise is made.

- Query one season/round at a time and join driver/team/photo data in SQL. Use set-based or lateral fallback selection in one query, not network queries inside a row loop.
- Put `race_id` first in standings composite primary keys to support round snapshot reads. The primary keys already supply indexes; do not duplicate them.
- Preserve `(season_year, round_number)` uniqueness and the referenced composite unique keys. Consider a partial published-round index only if EXPLAIN on representative seeded seasons demonstrates a need.
- Add a driver-entry lookup index starting with `driver_id` for driver history/fallback, and a constructor-entry lookup index starting with `constructor_id` for constructor history and FK checks. Add `race(circuit_id)` for venue references. Keep further indexes evidence-driven.
- Query calendar candidates using selected-season predicates and deterministic ordering. Do not cache a separate next-race record or silently retain stale results in application memory.
- No Redis, materialized standings, background refresh workers, or pool wrapper in the first implementation. Record EXPLAIN plans for representative read queries without asserting exact planner choices as tests.
- The initial local service uses finite connection/query deadlines and guaranteed close/rollback. Concrete timeout values are operational tuning, not product SLAs; verify the configured values and failure responses during bootstrap rather than claiming measured bounds here.

Dispositions: no performance policy change pending; query structure and indexes implement the approved lookup paths. Real deployment tuning remains outside this local plan.

## Failure modes and recovery

| Path | Realistic failure | Expected handling and planned proof |
|---|---|---|
| Migration | Invalid DDL partway through schema creation | Migration fails visibly; transaction rolls back; isolated migration test checks no partial schema acceptance. |
| Test setup | Test URL points at development storage | Refuse before destructive operations; verify actual target identity and test-only configuration; explicit guard test. |
| Read endpoint | PostgreSQL unavailable or query deadline reached | Clear database-unavailable error, never HTTP 200 empty data; F6 verifies lifecycle/error boundary. |
| WDC display | Driver absent from GP entry list | Keep official standings row; truthful status plus labelled earlier-entry fallback; F2. |
| Calendar | Race cancelled or round numbers swapped | Keep event IDs and references; update atomically; F1/F4. |
| Publication | WDC replaced but WCC write fails | Full transaction rollback including stage/timestamp; F5 synthetic writer. |
| Concurrent read | Publisher commits between metadata and entry query | One read snapshot; F5 orchestrated independent connections. |
| Featured event | Completed event lacks post-race standings | Keep event visible as awaiting standings; F4. |

Zero silent failure modes lack a planned assertion and error/state handling. These checks are proposals, not passing runtime evidence.

## Local development and repository layout

Use Docker Compose for PostgreSQL 17 and a Python 3.12 runner/API image so the host's detected Python 3.13 does not accidentally become the target runtime. Docker CLI presence was observed; daemon readiness and image availability are not yet verified.

Development PostgreSQL gets persistent storage. The test database is a separate disposable PostgreSQL service without a development volume, selected by explicit test configuration. Never infer a safe target solely from a database-name suffix. Concurrency tests use independent connections to that isolated database.

```text
README.md
.gitignore
.env.example
pyproject.toml
Dockerfile
compose.yaml
alembic.ini
migrations/
  env.py
  script.py.mako
  versions/0001_initial_schema.py
src/trackside/
  __init__.py
  main.py
  config.py
  db.py
  routes.py
  handlers.py
  dao.py
  schemas.py
tests/
  conftest.py
  fixtures/synthetic.sql
  test_schema.py
  test_queries.py
  test_transactions.py
  test_api.py
docs/
  db-design-walkthrough.md    existing beginner walkthrough
  db-er-diagram.png          existing user-managed illustration
  implementation-plan.md    this plan and decision record
```

This is 25 proposed new files including this plan, plus two existing documentation assets (27 total paths). It refines D1's approximate estimate without changing the accepted arrangement or scope. Generated lock data may be added during dependency resolution; the tree is not a promise to avoid necessary packaging files.

Pin resolved compatible dependency versions during bootstrap, including Alembic's migration dependencies and the Pytest/HTTP test client. Do not select prerelease Psycopg features merely because the default documentation site shows development documentation. Application SQL uses documented stable transaction/parameter APIs only.

## Implementation Tasks

Synthesized from this review's specification gaps and required proof of the approved design. Estimates are rough implementation-only planning ranges assuming one engineer/agent familiar with the stack; they are not benchmarked delivery commitments. No commits or PRs are created by this review.

- [x] **T1 (P1; human ~2–3h / agent ~30–60min) — Local foundation and isolated runtime**
  - Surfaced by: Architecture, source plan `db-design-walkthrough.md:342`, and F1/F6 environment prerequisites.
  - Files: `pyproject.toml`, `Dockerfile`, `compose.yaml`, `.env.example`, `.gitignore`, `README.md`, package/config skeleton, `tests/conftest.py`.
  - Implement Python 3.12/PostgreSQL 17 local execution, health checks, persistent dev storage, separate disposable test target, safe fixture lifecycle, environment validation, and finite DB deadlines.
  - Verify: Compose configuration validates; Python/PostgreSQL versions are checked inside the containers; unsafe test target is refused before mutation.
- [x] **T2 (P1; human ~3–5h / agent ~1–2h) — Initial schema and storage invariants**
  - Surfaced by: A3/A4, F1, and approved composite-key/nullability requirements.
  - Files: `alembic.ini`, `migrations/`, `tests/test_schema.py`, `tests/fixtures/synthetic.sql`.
  - Implement the eight tables, named constraints/indexes, classification codes, finite NUMERIC, and synthetic scenarios.
  - Verify: `alembic upgrade head` on isolated empty storage; `pytest tests/test_schema.py`; verify failure rollback and restrictive deletion behavior.
- [x] **T3 (P1; human ~3–5h / agent ~1–2h) — Standings and entry projection queries**
  - Surfaced by: A2/A3, F2/F3, and the approved historical/fallback contract.
  - Files: `src/trackside/dao.py`, `tests/test_queries.py`.
  - Implement season/round lookup, WDC/WCC official ordering, GP entries, constructor lists, historical/latest-photo projection, and truthful fallback states.
  - Verify: `pytest tests/test_queries.py` with transfers, DNS, inactive/sprint-only classification, unpublished lineups, and cross-season/future fallback adversaries.
- [x] **T4 (P1; human ~2–3h / agent ~30–60min) — Calendar and featured-event queries**
  - Surfaced by: A1 and F4.
  - Files: `src/trackside/dao.py`, `tests/test_queries.py`.
  - Implement revised calendar, season-specific selection, held completed/awaiting-publication events, postponed-event exclusion, rescheduling, and empty result.
  - Verify: calendar/next-race parameterized cases in `pytest tests/test_queries.py`; inspect representative query plans without enforcing planner snapshots.
- [x] **T5 (P1; human ~2–4h / agent ~45–90min) — Transaction boundary and concurrent-read proof**
  - Surfaced by: approved combined publication requirement and F5.
  - Files: `src/trackside/db.py`, `src/trackside/handlers.py`, `tests/test_transactions.py`.
  - Implement read snapshot/lifecycle and test atomic synthetic write publication using separate connections. No production ingestion endpoint or freshness engine.
  - Verify: `pytest tests/test_transactions.py`; deterministic writer failure, reader snapshot consistency, and clean rollback/close.
- [x] **T6 (P1; human ~3–5h / agent ~1–2h) — Read API and wire contracts**
  - Surfaced by: A2/A3/A4 and F6.
  - Files: `src/trackside/main.py`, `routes.py`, `handlers.py`, `schemas.py`, `tests/test_api.py`, `README.md`.
  - Implement the listed read routes with required season, explicit publication state, decimal strings, nulls, unknown-resource errors, and actual PostgreSQL-backed HTTP tests.
  - Verify: `pytest tests/test_api.py`, generated OpenAPI contract inspection, then the full `pytest` suite against isolated PostgreSQL.

No additional tasks from Code Quality or Performance; their requirements are incorporated into the owning tasks above rather than padded into separate work.

## Execution order and parallelization

Sequential implementation, no parallelization opportunity for this small shared package. T1 → T2 → T3 → T4 → T5 → T6. T3/T4 share the DAO and query fixtures, and T5/T6 share handlers and connection lifetime; separate worktrees would add merge coordination without a clear gain.

Milestone gates: M1 = T1/T2 passing; M2 = T3/T4/T5 passing; M3 = T6 and the full suite passing. Do not claim M1 proves future source freshness or production ingestion. One sequential implementation branch is sufficient; no PR split is required by this plan and no PR is authorized here.

## NOT in scope

- Production ingestion/authentication, scraper compatibility, stale-data rejection, duplicate replay, or complete-source verification: explicitly deferred by the user; do not expose a placeholder unprotected writer.
- AWS/Amplify, Netlify integration, CI/CD rollout, and moving Supabase data: follow the verified local foundation.
- Individual race/session results, contract periods, permanent constructor lineage, historical photo/calendar/publication versions: excluded from the approved domain scope.
- Caching layers, custom pooling frameworks, generic repositories, distributed workers, browser suites, and speculative monitoring dashboards: no present requirement justifies them.

TODOS.md updates: None. Existing deferrals are recorded here; do not manufacture a new backlog file.

## Evidence and reality checks

| Premise | Evidence | State |
|---|---|---|
| Existing repo contains documentation only | Directory inspection and absence of package/migration/test manifests | Verified |
| Domain behavior and local-test requirements are agreed | Source walkthrough and actual grill-me/D1–D5 answers | Verified as design decisions, not runtime behavior |
| Host has target Python 3.12 | Host probe found Python 3.13 instead; container target is proposed | Unverified runtime prerequisite |
| Docker execution is ready | CLI exists; daemon/images have not been exercised | Unverified runtime prerequisite |
| External scraper/frontend can use the future contract | Neither repository is available; integration deferred | Unverified external assumption, not a milestone prerequisite |

Unverified premises: 3. No timing, throughput, completeness, or source-version claim rests on them.

REALITY: premise-table pass 3 unverified premises explicitly identified; no runtime proof inferred from approval — docs/implementation-plan.md:587–597.
REALITY: already-done pass no existing implementation/commits to rebuild — docs/implementation-plan.md:27–32.
REALITY: surface-check finding Python 3.12 container execution and Docker readiness remain to verify in T1 — docs/implementation-plan.md:491–495.
REALITY: binding-decisions pass source decisions and D1–D5 retained — docs/implementation-plan.md:9–25 and docs/implementation-plan.md:83–271.
REALITY: numbers pass file counts are estimates refined to 25 new/27 total paths; effort estimates labelled unmeasured — docs/implementation-plan.md:531–537.
REALITY: deferred-asks pass scraper/ingestion/cloud deferrals stay explicit — docs/implementation-plan.md:578–585.
REALITY: pr-count pass one sequential branch; no PR creation authorized or extra PR gates — docs/implementation-plan.md:572–576.
REALITY: transaction-semantics pass explicit handler transaction/read snapshot and synthetic interleaving proof specified — docs/implementation-plan.md:291–324.
REALITY: prior-art pass stable PostgreSQL/Psycopg behavior reused; no vendor patch or custom repository/pool framework — docs/implementation-plan.md:614–618.
REALITY: contract-assumptions pass external integrations remain unverified and deferred — docs/implementation-plan.md:587–597.
REALITY: dependency-fallback pass M1/M2 operate on synthetic records without external scraper or cloud — docs/implementation-plan.md:65–81.
REALITY: obligation-tiers pass storage/API invariants are P1; optional infrastructure remains out of scope — docs/implementation-plan.md:535–585.

Automated PLAN_REALITY validation is unavailable: its TypeScript helper requires Bun, which is absent. The rows above are a manual record, not an automated pass.

## References

- [PostgreSQL 17 numeric types](https://www.postgresql.org/docs/17/datatype-numeric.html): unconstrained NUMERIC does not coerce scale; special non-finite values need explicit rejection.
- [Psycopg transaction management](https://www.psycopg.org/psycopg3/docs/basic/transactions.html): explicit transactions, autocommit behavior, rollback, and transaction characteristics. The retrieved page labels itself development documentation; use only stable APIs confirmed against the dependency version pinned at implementation.
- Existing repository precedent: none. PostgreSQL SQL/constraints and standard Psycopg transaction contexts are preferred over new application abstractions.

## Outside voice and tooling coverage

Outside review is normally automatic. The stored codex_reviews setting is unset, not an explicit opt-out. No Codex CLI is available in the shell, and this host does not offer the Plan-agent/TaskStop/background-timer combination required by the skill's bounded native fallback. No outside reviewer was launched, and no independent clean-review credit is claimed.

Outside voice unavailable: Codex CLI absent and bounded fallback tools unavailable. Fix: configure the approved outside-review CLI/runtime, then rerun this review. Continuing with the native plan and explicitly missing outside coverage. (OUTSIDE_VOICE_UNAVAILABLE)

The TypeScript reality/task/brain-cache helpers also cannot run without Bun. The native engineering review, owner decisions, and implementation document remain readable independently. Automatic completion is not claimed until the required review-log command succeeds.

## Completion summary

- Step 0: scope accepted as-is; smaller arrangement accepted by D1.
- Reality rows: 12 manual rows recorded; automated validation unavailable; 3 unverified premises.
- Architecture: 4 specification issues, each resolved by D2–D5.
- Code quality: no additional issues found; implementation absent.
- Test review: diagram produced; 6 uncovered proposed test families mapped to concrete tests/value cards.
- Performance: no additional issues found; query/index strategy recorded, no measured performance claims.
- NOT in scope / What already exists: written.
- TODOS.md: None.
- Failure modes: no planned path lacks both handling and a required assertion; none are claimed executed.
- Owner decisions: none unresolved for the local implementation sequence. Ingestion/source policy and deployment remain explicitly deferred future scope.
- Outside voice: unavailable; no independent coverage.
- Parallelization: 0 parallel lanes; 1 sequential implementation stream.
- Lake Score: N/A; choices differed in organization or contract semantics, not scored test-depth options.
- Required gstack completion log: attempted and failed with `bun: command not found` (helper line 294); formal completion is BLOCKED, not machine-cleared. An initial native-shell argument error was retried using a fixed script before confirming the missing runtime.

## Suppressed findings

None. Speculation about unavailable scraper/frontend behavior was not promoted to a defect.

## Verification artifacts

The complete QA plan and flat task rows were saved in the resolved gstack project state directory, separate from executable repository tests:

- `/home/hahnt/.gstack/projects/devlin-hahn04-Trackside_DB/hahnt-main-eng-review-test-plan-20261228-233111.md`
- `/home/hahnt/.gstack/projects/devlin-hahn04-Trackside_DB/tasks-eng-review-main-20261228-233111.jsonl`

The TypeScript task aggregation helper is unavailable, so these task rows have not been registered through `gstack-tasks add`. No claim of automatic aggregation/discovery validation is made. The same six tasks and required assertions are visible in this document. The required review-log helper was attempted and failed because `bun` was not found. Restore Bun and rerun the helper/review before claiming formal gstack sign-off; the saved implementation decisions remain usable.

## Milestone 1 delivery record

The database foundation is implemented. The runtime and schema are defined in `compose.yaml`, `Dockerfile`, `pyproject.toml`, `src/trackside/config.py`, and the manually authored `migrations/versions/0001_initial_schema.py`. Synthetic records and executable tests are under `tests/`. Setup commands are in [README.md](../README.md).

Verified against Docker Desktop's Linux engine:

- Python 3.12 and PostgreSQL 17, with separate persistent-development and disposable-test services.
- Compose configuration and image builds.
- The full suite passes **135 tests** against real PostgreSQL, including a newly initialized test database.
- Development-service startup and migration verified in a separate temporary Compose project. Two upgrades completed successfully, and Alembic reported `0001 (head)`.
- Development migration authenticated with a percent-encoded password containing reserved URL characters.
- Eight domain tables plus Alembic's version table were present. Round numbers and positions are `SMALLINT`, matching the diagram.
- The real initial revision was deliberately made to fail after beginning schema creation; no partial domain tables or revision marker were committed.
- Synthetic WDC/WCC writes, failure rollback, and repeatable-read visibility were verified using independent connections.
- Dependency consistency check passed. The temporary development-check container and volume were removed; existing user development storage was not reset.

The test runner verifies both configured and connected test identities before test schema creation or cleanup. Individual tests use isolated schemas. Fixtures are loaded only into test schemas, not automatically into development storage.

This completes M1 only. Production DAO/handler queries, the HTTP API, source completeness/freshness checks, and production ingestion are not implemented. The transaction tests prove the synthetic database boundary, not a future ingestion service. Bun is not required to build or test this milestone.

## Milestone 2 delivery record

`src/trackside/dao.py`, `db.py`, and `handlers.py` implement the native production
read layer. No schema, dependency, or HTTP-route change was required. The current
ER diagram and migration `0001` remain valid.

- The nine handlers listed in README implement seasons, WDC/WCC, constructor
  lists/entries, driver lists/history, calendars, and next-race selection.
- Results are native dictionaries with status/selection/publication/data.
  `ResourceNotFound` distinguishes unknown resources, while known unpublished
  selections return `not_published`; database failures propagate.
- Official positions drive ordering. Historical GP teams remain separate from
  latest photos and labelled earlier-entry display fallback. Hidden lineup rows
  cannot become current entries or leak into fallback/season-driver lists.
- Each handler enters one managed repeatable-read, read-only context. Direct
  context users also receive an active read-only transaction; they do not need a
  second transaction block. The context closes on success or exception.
- Tests exercise real handler reads while an independent writer commits between
  metadata and payload queries. They verify within-response consistency, not a
  snapshot shared by separate HTTP requests.
- The application URL preserves PostgreSQL search-path options and percent-encoded
  credentials; connection/query/lock deadlines remain 5s/10s/3s. Test mutation
  guards remain unchanged. Season/round validation matches SMALLINT, while IDs
  retain the INTEGER range.
- Native points remain Decimal and timestamps remain aware datetime. JSON strings
  and HTTP statuses are still the M3 transport contract, not implemented endpoints.

Independent parent verification used a fresh owned Docker project, separate from
both development and worker verification projects. The focused production-query
recipe passed **48 cases**. The complete M1+M2 suite passed **194 tests**, with no
failures, errors, or skips. The full suite includes the EXPLAIN diagnostic; that
diagnostic is not additional behavioral coverage or a performance benchmark.

Full JSON EXPLAIN trees for actual WDC, WCC, and next-race SQL were retained in
JUnit and inspected. Existing M1 indexes were used; no new index or production
performance claim was justified at synthetic-fixture scale.

Evidence is under `.artifacts/verification/m2-4c14b5b1eb42/`, including commands,
focused/full JUnit output, query-plan summary, and cleanup state. Inspection found
zero temporary test schemas and public revision `0001`; the owned container and
network were removed and evidence survives on the host. Earlier failed worker
iterations are preserved separately with their fixes; they are not reported as
passing runs.

The verification skill and feature map now cover actual M2 queries, calendar
selection, and handler/read-context concurrency. M3 HTTP, ingestion/source policy,
and cloud deployment remain unimplemented.

## Milestone 3 delivery record

`src/trackside/main.py`, `routes.py`, and `schemas.py` expose the nine agreed
read-only GET routes. No SQL, handler, fixture, schema, or migration change was
needed. The Router–Handler–DAO structure and migration `0001` remain intact.

- Synchronous routes validate required season, optional supported round, and
  bounded IDs before calling the existing handlers. Pydantic models declare
  typed envelopes, rows, classifications, timestamps, and explicit nulls.
- Exact finite NUMERIC/Decimal points serialize as decimal strings without
  rounding. Both WDC and WCC round-trip values beyond binary float precision,
  including negative corrections. Populated NUMERIC coordinates are strings too.
- Known unpublished selections return 200 with `not_published` and empty data;
  known empty collections are available, and no next-race candidate is null.
- Missing resources return 404 with `{"error":{"code":"season_not_found"}}`
  or the corresponding round/driver/constructor code. Invalid inputs retain
  FastAPI's standard 422 response. Operational/interface failures, including
  statement cancellation, return sanitized 503 `database_unavailable`; SQL
  programming errors remain 500 rather than invented empty success.
- Each handler still closes its read snapshot/connection before serialization.
  The app creates no startup connection pool and runs no migrations or seed.
- Pinned FastAPI 0.115.14, Pydantic 2.11.7, Uvicorn 0.35.0, and test-only HTTPX
  0.28.1 resolved successfully in Python 3.12.16. `pip check` found no broken
  requirements. Compose adds a dev-profile API bound to `127.0.0.1:8000`, using
  explicit `DATABASE_URL` and waiting for healthy `dev-db`.

Independent parent verification used owned project
`trackside-verify-bba9036ecaad` with PostgreSQL 17 on tmpfs, no host DB port or
development service. The focused API run passed **42 tests**; the complete
M1–M3 suite passed **236 tests**, with no failures, errors, or skips. The checks
include generated OpenAPI, real statement-timeout cancellation and connection
refusal, 500 programming-error behavior, and closed connections on exit. One
third-party Starlette/AnyIO deprecation warning appeared; it did not fail tests.

A separate smoke probe launched the actual Uvicorn entry point inside the test
image and used TCP HTTP requests against the isolated migrated database.
`/api/v1/seasons`, `/openapi.json` (nine paths), and `/docs` returned 200. The
empty public test schema produced the expected available empty seasons list.
The probe terminated its server; no development API was started.

Evidence is retained in `.artifacts/verification/bba9036ecaad/`, including the
command/result record, API/full-suite JUnit, and summary. Inspection confirmed
zero temporary test schemas and public revision `0001`; owned containers and
network were removed. The verification manual now includes an HTTP API recipe.

This proves the local read API, not frontend/scraper integration, external source
accuracy, production ingestion, authentication, cloud deployment, or production
performance. No commit or PR was requested or created for this milestone.

## GSTACK REVIEW REPORT (historical planning baseline)

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | Not run | Scope & strategy | 0 | Not run | Existing office-hours/grill-me decisions retained; no new strategy review. |
| Outside Review | Codex / automatic plan outside voice | Independent second opinion | 0 completed | Unavailable | No Codex CLI; required bounded native fallback tools absent. |
| Eng Review | `/plan-eng-review` | Architecture & tests | 1 native review, not logged | BLOCKED automated completion | 4 architecture gaps resolved, 6 planned test families; required log failed because Bun is missing. |
| Design Review | Not applicable | UI/UX | 0 | Not applicable | Backend-only plan. |
| DX Review | Not run | Developer experience | 0 | Not run | Local runtime/setup included in native architecture review. |

**OUTSIDE COVERAGE:** Codex, plan-review phase, unavailable; no independent review result.

**VERDICT:** Local implementation sequence and architecture are documented with owner decisions. Formal gstack completion is not cleared until the required log succeeds; this is not evidence of a tested backend.

NO UNRESOLVED DECISIONS
