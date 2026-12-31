# Trackside database design walkthrough

Trackside stores Formula 1 calendars, Grand Prix entry lineups, and official championship standings.

The design follows one simple rule:

> **Lineups record who was entered for which team. Standings record official championship totals.**

## 1. The big picture

The database has eight tables, grouped by what they describe:

| Group | Tables | Purpose |
|---|---|---|
| Championship calendar | `season`, `circuit`, `race` | Which season and weekend are we looking at? |
| People and teams | `driver`, `season_constructor` | Who are the drivers and teams? |
| Grand Prix lineup | `round_lineup` | Which team was each driver entered for at that Grand Prix? |
| Championship standings | `driver_standings`, `constructor_standings` | What were the official cumulative points and positions after that round? |

These are championship snapshots, not individual race finishing results.

The initial version supports selected seasons from **2014 onward**, not necessarily every year in that range. Earlier eras need a separate review of numbering and entry rules before import.

## 2. ER diagram

![Trackside database ER diagram](db-er-diagram.png)

### Keys and nullability

- **PK:** primary key.
- **FK:** foreign key.
- **UK:** unique key.
- Multiple PK fields in one table form one combined primary key.
- Nullable fields are explicitly labelled in the updated diagram; all other fields are required.
- Each child row references exactly one parent for each relationship shown.
- Each parent can have zero or many child rows.

The nullable fields are:

| Table | Nullable fields | Reason |
|---|---|---|
| `driver` | `photo_url` | A photo may not be available yet. |
| `season_constructor` | `logo_url` | A logo may not be available yet. |
| `circuit` | `city`, `latitude`, `longitude` | Optional location details may be unknown. |
| `race` | `round_number` | The event may have no assigned official round. |
| `race` | `race_start`, `sprint_start` | Schedule times may be unconfirmed, or there may be no sprint. |
| `race` | `standings_updated_at`, `lineup_published_at` | The corresponding dataset has not been published yet. |
| Both standings tables | `position` | Only for an explicitly supported unranked/excluded classification. |

Missing optional information does not block valid core records. The backend returns empty values rather than inventing photos, times, coordinates, or racing numbers. Required identities, relationships, and standings facts must still be valid.

### Additional database constraints

The diagram shows the tables and relationships, but some rules apply to combinations of columns.

**Unique combinations:**

- `RACE`: `(season_year, round_number)`
  - Assigned round numbers must be unique within a season. Multiple events may have no assigned round; use PostgreSQL's default unique-constraint behavior, which permits multiple null values.
- `SEASON_CONSTRUCTOR`: `(season_year, constructor_key)`
- `ROUND_LINEUP`: `(race_id, driver_number)`

**Same-season enforcement:**

- `ROUND_LINEUP` and `CONSTRUCTOR_STANDINGS` must reference a race and constructor belonging to the same season.

**Composite foreign keys in both tables:**

- `(race_id, season_year)` → `RACE (race_id, season_year)`
- `(constructor_id, season_year)` → `SEASON_CONSTRUCTOR (constructor_id, season_year)`

**Required unique reference keys:**

- `RACE`: `(race_id, season_year)`
- `SEASON_CONSTRUCTOR`: `(constructor_id, season_year)`

The `season_year` columns in these composite relationships are required.

**Why this matters:** marking individual columns as FK does not, by itself, prevent a 2027 race from being linked to a 2026 constructor. The composite foreign keys enforce that rule by checking the identifier and season together.

### Field rules

- Assigned round numbers must be positive.
- Driver numbers are **1–99** for the initial modern-era scope.
- Championship points use finite exact decimal values: unconstrained PostgreSQL `NUMERIC`, Python `Decimal`, and decimal strings in JSON. Do not round them to a fixed scale or convert them to floats.
- Ranked championship entries require a positive position.
- An empty position requires an explicit supported unranked/excluded classification.
- A missing rank must not automatically be interpreted as an unranked/excluded classification.
- `sprint_start` must be empty when `has_sprint` is false. It may also be empty while a sprint time is unconfirmed.
- Latitude must be between -90 and 90; longitude must be between -180 and 180.
- Referenced historical records are protected from cascading deletions.

### Meaning of the main state fields

| Field | Meaning |
|---|---|
| `race.status` | `scheduled`, `completed`, `postponed`, or `cancelled`. |
| `race.standings_stage` | `pending`, `post_sprint`, or `post_race`. |
| `race.standings_updated_at` | Last successful publication or correction of the combined WDC/WCC snapshot; empty before publication. |
| `race.lineup_published_at` | Publication timestamp of the complete GP entry lineup; empty until available. |
| `classification_status` | Normalized application code: `ranked`, `unranked`, or `excluded`. Ranked entries require a positive position; the other two require an empty position. Source-label mapping belongs to later ingestion. |

### Important behavior—not additional relationships

- `ROUND_LINEUP` records Grand Prix entrants, including **DNS (did not start)** drivers. It excludes practice-only and sprint-only participants.
- A driver may appear in WDC standings without a matching GP entry.
- Standings and lineups publish independently.
- Missing lineup data means entry status **unknown**, not automatically “not entered.”
- Driver photos are the latest supplied photos; historical team membership comes from the selected round's entry.
- WDC and WCC totals are stored independently.
- Each round retains its latest accepted official standings snapshot.
- An ongoing race remains in the next-race slot until it is marked completed **and** its post-race WDC/WCC standings are published. Cancelled events are skipped.

## 3. The eight tables

### `season` — one championship year

- **Primary key:** `year`
- Example: `2027`.

Other tables use `season_year` to reference this year. There is no separate `season_id` to keep track of.

### `driver` — a permanent driver identity

- **Primary key:** `driver_id`
- **Fields:** `driver_key`, `name`, `photo_url`, `updated_at`

A driver keeps the same identity when changing teams or racing numbers. `driver_key` is a unique, stable application identifier, not a racing number or a display name.

`photo_url` stores the latest supplied driver photo. Updating it also updates the photo shown on historical screens; this version does not preserve historical photo versions.

### `season_constructor` — a team in a particular season

- **Primary key:** `constructor_id`
- **Fields:** `season_year`, `constructor_key`, `name`, `logo_url`, `updated_at`

A team's 2027 record is separate from its 2028 record. This allows its name and branding to differ between seasons. `constructor_key` identifies the team within a season.

### `circuit` — reusable venue information

- **Primary key:** `circuit_id`
- **Fields:** `circuit_key`, `name`, `city`, `country`, `latitude`, `longitude`

Many races can reference the same circuit, including races in different seasons. `circuit_key` is a unique, stable venue identifier.

### `race` — one championship weekend

- **Primary key:** `race_id`
- **Fields:** `season_year`, `circuit_id`, `round_number`, `name`, `race_start`, `has_sprint`, `sprint_start`, `status`, `standings_stage`, `standings_updated_at`, `lineup_published_at`

The race connects a season, a round number, and a circuit. It also stores scheduling information and whether its published standings are pending, post-sprint, or post-race.

`status` describes the weekend: scheduled, completed, postponed, or cancelled. It is separate from standings publication: a completed race may still be waiting for standings ingestion.

The complete GP entry lineup has its own publication timestamp. Standings can therefore be available while the lineup is still unknown, or vice versa.

### `round_lineup` — a driver's Grand Prix entry

- **Combined primary key:** `(race_id, driver_id)`
- **Other fields:** `season_year`, `constructor_id`, `driver_number`

Each row means: **this driver was entered for this Grand Prix, with this team and number.**

Include DNS drivers. Exclude practice-only and sprint-only participants. An entry does not prove that the driver started or finished the Grand Prix, and it does not describe an employment contract.

This replaces assignment start/end rounds. A normal season repeats a driver's lineup across weekends; a transfer or substitute simply changes the relevant weekend rows. The repeated data makes historical queries and constraints easier to understand.

`season_year` is deliberately included so the database can enforce that the race and constructor belong to the same season.

### `driver_standings` — official cumulative WDC standings

- **Combined primary key:** `(race_id, driver_id)`
- **Other fields:** `points`, `position`, `classification_status`, `updated_at`

Each row stores a driver's official World Drivers' Championship total and position at that round's latest published stage. Points are cumulative, not just points earned in that race.

A driver can have a standings row without a lineup row for that weekend. Missing a race does not remove a driver from the championship.

Keep explicitly unranked or excluded championship entries with their official classification status and an empty position. Return ranked entries first in official position order, then explicitly unranked entries with a status label and a stable identity-based ordering. A disqualification from one race does not automatically mean exclusion from the championship.

### `constructor_standings` — official cumulative WCC standings

- **Combined primary key:** `(race_id, constructor_id)`
- **Other fields:** `season_year`, `points`, `position`, `classification_status`, `updated_at`

Each row stores a team's official World Constructors' Championship total and position. These totals are supplied independently from driver standings.

As in `round_lineup`, `season_year` allows the database to enforce same-season relationships.

The same classification and ordering rules used for driver standings apply here.

## 4. Example: a mid-season transfer

Suppose Driver A represents Team Red through round 12 and Team Blue from round 13.

| Round | Driver | Team in `round_lineup` |
|---|---|---|
| 12 | Driver A | Team Red |
| 13 | Driver A | Team Blue |

- Driver A keeps the same `driver_id` and their full official WDC total.
- Team Red retains the points officially credited to Team Red.
- Team Blue has its own official WCC total.
- Looking back at round 12 still identifies Team Red as Driver A's team for that weekend.

**Never calculate a team's WCC total by adding the cumulative WDC totals of its current drivers.** Transfers and official penalties make that unreliable.

## 5. Substitutes and returning drivers

If Driver B replaces Driver A for round 8:

- Round 8 has a lineup row for Driver B representing the team.
- Driver A has no GP entry row for that weekend, but can remain in WDC standings. This assumes the complete GP entry lineup has been published and Driver A is absent from it.
- When Driver A returns at round 9, their lineup row appears again.

No assignment ranges need to be closed, split, or reopened. A sprint-only participant may still appear in WDC standings without a GP entry row; this version does not store separate sprint entry lineups.

## 6. Historical teams and latest photos

Historical facts and presentation assets are resolved separately:

| Information | Source |
|---|---|
| Points and position at the selected round | Standings tables |
| Team entered for at the selected Grand Prix | `round_lineup` |
| Latest supplied driver photo | `driver.photo_url` |
| Team name and logo for that season | `season_constructor` |

A historical screen can therefore show Driver A under Team Red with their newer Team Blue photo. The photo does not change the historical team relationship or where championship points belong.

Queries use a `LEFT JOIN` so a missing GP entry does not remove a driver from standings. The backend resolves entry status and display fallbacks:

| Lineup publication | Matching GP entry | Response entry status |
|---|---|---|
| Not published | Unknown; do not infer from missing or provisional rows | `unknown` |
| Complete lineup published | Present | `entered` |
| Complete lineup published | Absent | `not_entered` |

If the driver has no usable entry for the selected round, supply the last-known team and number from an earlier published GP lineup **in the same season**, clearly marked as fallback information. Do not borrow from future rounds or other seasons. If no earlier entry exists, leave those display fields empty.

Keep the actual entry relationship separate from the display fallback. For example, an inactive driver's response could contain:

```text
entry_status: not_entered
represented_team: empty
display_team: Team Red
display_number: 12
display_source: previous_entry_this_season
```

These are derived API response fields, not additional database tables. They let the frontend render a complete row without pretending the driver was entered for that Grand Prix. The three-state `entry_status` replaces the earlier proposed two-state `entered_for_round` flag.

## 7. Sprint weekends and standings updates

Each driver or team has one cumulative standings row per round.

| Publication stage | Example driver total |
|---|---|
| Previous round | 100 |
| Current round: `post_sprint` | 108 |
| Current round: `post_race` | 133 |

The current round's value changes from 108 to 133; both versions are not retained. Each earlier round keeps its own latest accepted official snapshot.

`race.standings_stage` identifies the currently published stage:

- `pending`: no standings published yet.
- `post_sprint`: standings include the sprint.
- `post_race`: standings include the Grand Prix.

WDC rows, WCC rows, and the race's publication metadata must be updated in one transaction. If any part fails, the whole update rolls back. Older sprint data must not replace post-race standings.

Official corrections may reduce points. A correction for round 5 replaces round 5's snapshot; a penalty appearing in round 10 does not automatically cause the backend to rewrite rounds 1–9. Accept official round-specific data instead of recalculating history. Earlier published versions are not exposed.

Scraper integration, source freshness, duplicate-submission handling, and complete-dataset validation will be designed during the ingestion phase.

## 8. Season selection, calendar changes, and API behavior

### Select a season explicitly

The frontend can offer a season dropdown. The backend returns exactly the requested season, with no silent fallback to another year.

- A 2026 request returns 2026 data.
- A 2027 request before standings publication returns “standings not yet available,” not invented zero-point standings.
- The 2027 calendar remains independently available.
- Distinguish an existing season with unpublished standings from a season that does not exist.

The API returns HTTP 200 with `status: not_published` and `data: []` for an existing unpublished selection. Published standings return `status: available`. Unknown seasons or rounds return HTTP 404 with a resource-specific error code; malformed or missing required selection parameters return HTTP 422.

The dropdown lists available seasons, not every season since 2014.

### Follow the revised official calendar

Keep each event's `race_id` stable when its date or official round number changes. Entries and standings reference this permanent identity, not the round number alone.

Retain cancelled events. If an event no longer has an assigned official round, its `round_number` is empty. Update related round numbers transactionally when the official calendar is revised. This version keeps the latest calendar, not a history of every earlier schedule.

### Match constructor lineups to the standings round

When no round is specified, resolve standings from the highest published round in the selected season. Constructor driver lists default to that same round, not a newer upcoming lineup. Return the resolved round and publication state in the response.

To show an upcoming Grand Prix lineup, select that race explicitly. If the requested lineup is not published, return that state instead of silently substituting another round. Before the first standings publication, a lineup also needs an explicit race selection.

### Keep the ongoing race in the next-race slot

The next-race slot includes the current Grand Prix until both conditions hold:

```text
race.status = completed
AND race.standings_stage = post_race
```

Here, “results obtained” means both official post-race WDC and WCC standings have been successfully published, not individual race finishing results.

Passing the scheduled start time does not advance the slot. A completed race waiting for standings remains visible and can be labelled “Awaiting standings.” Cancelled events are skipped. Completion and publication delays can therefore keep an old weekend visible; that is an accepted behavior.

The calendar retains untimed postponed events, but they do not hold the next-race slot. They become eligible again when rescheduled with a known time. This does not change the rule for retaining a known ongoing race until completion and post-race publication.

## 9. Other important rules

- Use exact decimal values for points, not floating-point numbers.
- Store official positions and order responses by them; do not rank drivers solely by points.
- Use timezone-aware timestamps for schedules and updates.
- Protect referenced historical records from cascading deletions.
- Resolve the latest standings from the highest published round within the selected season, not simply the latest modified row.
- Derive the next-race slot from calendar and publication state rather than maintaining a separate next-race table.
- Return joined, ordered, presentation-ready data from the backend.

## 10. What this version does not model

- Individual race finishing results or session results.
- Separate historical post-sprint snapshots after post-race publication.
- Continuous driver contracts or reasons for replacements.
- Historical versions of driver photos.
- Separate sprint entry lineups.
- Earlier calendar versions or earlier published standings revisions.
- Permanent constructor lineage across multiple seasons.
- A points-calculation engine or per-driver breakdown of a constructor's points.

These can be added if the application needs them. They are not required to display official championship standings and historical weekend lineups.

## 11. Local validation and implementation status

Milestone 1 implements the schema and synthetic fixtures. Milestone 2 implements production read queries, native handlers, and consistent read snapshots. Milestone 3 adds nine read-only FastAPI routes, typed JSON envelopes, and PostgreSQL-backed HTTP tests. The runtime is PostgreSQL 17 with Python 3.12 in Docker. See [README.md](../README.md) for setup, routes, handler signatures, and test commands. Scraper and frontend integration remain deferred.

The database and read-layer checks cover:

- Transfers, substitutes, returning drivers, DNS entrants, and number changes.
- Same-season enforcement, combined primary keys, and unique racing numbers.
- Standings retained for drivers without GP entries, including sprint-only participants.
- Unknown entry status before complete lineup publication.
- Same-season historical relationships and production display fallback that excludes future, unpublished, and other-season entries.
- Historical team information alongside the latest supplied photo.
- Ranked and explicitly unranked/excluded championship entries.
- Independent lineup and standings publication.
- Sprint-to-race updates, official corrections that reduce points, and transaction rollback.
- Cancelled events, revised round numbers, and events without assigned rounds.
- Separate lineup/standings publication metadata, season-specific native response states, and default constructor lineups matching the standings round.
- Calendar revisions and the production next-race selection rule, including completed events held until post-race publication.
- Actual handler reads that remain consistent when an independent writer commits between metadata and payload queries.
- Managed read contexts that reject writes, preserve exact values and schema options, enforce deadlines, and close on success or error.
- HTTP validation, publication-aware 200 responses, resource-specific 404 errors, sanitized database-unavailable 503 errors, exact decimal strings, and explicit JSON nulls.

The [implementation plan and engineering review](implementation-plan.md) locks the flat Router–Handler–DAO structure, schema/classification rules, decimal representation, response states, untimed-postponement behavior, transaction boundaries, and test sequence. Source freshness and ingestion mechanics remain deferred; the schema alone does not guarantee them.

The schema, production Python read layer, and read-only HTTP API are implemented. Handler results retain native `Decimal`, aware timestamps, and `None`; Pydantic serializes the API responses. No new tables or migration were needed for M2 or M3, so the ER diagram remains unchanged. Delivery records and deferred ingestion work remain in the [implementation plan](implementation-plan.md).
