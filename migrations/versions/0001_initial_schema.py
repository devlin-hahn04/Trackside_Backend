"""Eight-table championship domain. Raw DDL is the schema source of truth."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE season (
            year SMALLINT CONSTRAINT pk_season PRIMARY KEY,
            CONSTRAINT ck_season_modern_year CHECK (year >= 2014)
        );
        CREATE TABLE driver (
            driver_id INTEGER GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_driver PRIMARY KEY,
            driver_key TEXT NOT NULL CONSTRAINT uq_driver_key UNIQUE,
            name TEXT NOT NULL,
            photo_url TEXT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE season_constructor (
            constructor_id INTEGER GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_season_constructor PRIMARY KEY,
            season_year SMALLINT NOT NULL,
            constructor_key TEXT NOT NULL,
            name TEXT NOT NULL,
            logo_url TEXT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT fk_constructor_season FOREIGN KEY (season_year) REFERENCES season(year) ON DELETE RESTRICT,
            CONSTRAINT uq_constructor_season_key UNIQUE (season_year, constructor_key),
            CONSTRAINT uq_constructor_id_season UNIQUE (constructor_id, season_year)
        );
        CREATE TABLE circuit (
            circuit_id INTEGER GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_circuit PRIMARY KEY,
            circuit_key TEXT NOT NULL CONSTRAINT uq_circuit_key UNIQUE,
            name TEXT NOT NULL,
            city TEXT,
            country TEXT NOT NULL,
            latitude NUMERIC,
            longitude NUMERIC,
            CONSTRAINT ck_circuit_latitude CHECK (latitude BETWEEN -90 AND 90),
            CONSTRAINT ck_circuit_longitude CHECK (longitude BETWEEN -180 AND 180)
        );
        CREATE TABLE race (
            race_id INTEGER GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_race PRIMARY KEY,
            season_year SMALLINT NOT NULL,
            circuit_id INTEGER NOT NULL,
            round_number SMALLINT,
            name TEXT NOT NULL,
            race_start TIMESTAMPTZ,
            has_sprint BOOLEAN NOT NULL,
            sprint_start TIMESTAMPTZ,
            status TEXT NOT NULL,
            standings_stage TEXT NOT NULL,
            standings_updated_at TIMESTAMPTZ,
            lineup_published_at TIMESTAMPTZ,
            CONSTRAINT fk_race_season FOREIGN KEY (season_year) REFERENCES season(year) ON DELETE RESTRICT,
            CONSTRAINT fk_race_circuit FOREIGN KEY (circuit_id) REFERENCES circuit(circuit_id) ON DELETE RESTRICT,
            CONSTRAINT uq_race_season_round UNIQUE (season_year, round_number),
            CONSTRAINT uq_race_id_season UNIQUE (race_id, season_year),
            CONSTRAINT ck_race_round CHECK (round_number > 0),
            CONSTRAINT ck_race_sprint_time CHECK (has_sprint OR sprint_start IS NULL),
            CONSTRAINT ck_race_status CHECK (status IN ('scheduled', 'completed', 'postponed', 'cancelled')),
            CONSTRAINT ck_race_standings_stage CHECK (standings_stage IN ('pending', 'post_sprint', 'post_race')),
            CONSTRAINT ck_race_publication_time CHECK (
                (standings_stage = 'pending' AND standings_updated_at IS NULL) OR
                (standings_stage <> 'pending' AND standings_updated_at IS NOT NULL)
            ),
            CONSTRAINT ck_race_post_sprint CHECK (standings_stage <> 'post_sprint' OR has_sprint)
        );
        CREATE TABLE round_lineup (
            race_id INTEGER NOT NULL,
            driver_id INTEGER NOT NULL,
            season_year SMALLINT NOT NULL,
            constructor_id INTEGER NOT NULL,
            driver_number SMALLINT NOT NULL,
            CONSTRAINT pk_round_lineup PRIMARY KEY (race_id, driver_id),
            CONSTRAINT uq_lineup_race_number UNIQUE (race_id, driver_number),
            CONSTRAINT ck_lineup_number CHECK (driver_number BETWEEN 1 AND 99),
            CONSTRAINT fk_lineup_driver FOREIGN KEY (driver_id) REFERENCES driver(driver_id) ON DELETE RESTRICT,
            CONSTRAINT fk_lineup_race_season FOREIGN KEY (race_id, season_year) REFERENCES race(race_id, season_year) ON DELETE RESTRICT,
            CONSTRAINT fk_lineup_constructor_season FOREIGN KEY (constructor_id, season_year) REFERENCES season_constructor(constructor_id, season_year) ON DELETE RESTRICT
        );
        CREATE TABLE driver_standings (
            race_id INTEGER NOT NULL,
            driver_id INTEGER NOT NULL,
            points NUMERIC NOT NULL,
            position SMALLINT,
            classification_status TEXT NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT pk_driver_standings PRIMARY KEY (race_id, driver_id),
            CONSTRAINT fk_driver_standings_race FOREIGN KEY (race_id) REFERENCES race(race_id) ON DELETE RESTRICT,
            CONSTRAINT fk_driver_standings_driver FOREIGN KEY (driver_id) REFERENCES driver(driver_id) ON DELETE RESTRICT,
            CONSTRAINT ck_driver_standings_points CHECK (points NOT IN ('NaN'::NUMERIC, 'Infinity'::NUMERIC, '-Infinity'::NUMERIC)),
            CONSTRAINT ck_driver_standings_classification CHECK (classification_status IN ('ranked', 'unranked', 'excluded')),
            CONSTRAINT ck_driver_standings_position CHECK (
                (classification_status = 'ranked' AND position IS NOT NULL AND position > 0) OR
                (classification_status IN ('unranked', 'excluded') AND position IS NULL)
            )
        );
        CREATE TABLE constructor_standings (
            race_id INTEGER NOT NULL,
            constructor_id INTEGER NOT NULL,
            season_year SMALLINT NOT NULL,
            points NUMERIC NOT NULL,
            position SMALLINT,
            classification_status TEXT NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT pk_constructor_standings PRIMARY KEY (race_id, constructor_id),
            CONSTRAINT fk_constructor_standings_race_season FOREIGN KEY (race_id, season_year) REFERENCES race(race_id, season_year) ON DELETE RESTRICT,
            CONSTRAINT fk_constructor_standings_constructor_season FOREIGN KEY (constructor_id, season_year) REFERENCES season_constructor(constructor_id, season_year) ON DELETE RESTRICT,
            CONSTRAINT ck_constructor_standings_points CHECK (points NOT IN ('NaN'::NUMERIC, 'Infinity'::NUMERIC, '-Infinity'::NUMERIC)),
            CONSTRAINT ck_constructor_standings_classification CHECK (classification_status IN ('ranked', 'unranked', 'excluded')),
            CONSTRAINT ck_constructor_standings_position CHECK (
                (classification_status = 'ranked' AND position IS NOT NULL AND position > 0) OR
                (classification_status IN ('unranked', 'excluded') AND position IS NULL)
            )
        );
        CREATE INDEX ix_lineup_driver ON round_lineup (driver_id, race_id);
        CREATE INDEX ix_lineup_constructor ON round_lineup (constructor_id, race_id);
        CREATE INDEX ix_race_circuit ON race (circuit_id);
    """)


def downgrade():
    op.execute("""
        DROP TABLE constructor_standings;
        DROP TABLE driver_standings;
        DROP TABLE round_lineup;
        DROP TABLE race;
        DROP TABLE circuit;
        DROP TABLE season_constructor;
        DROP TABLE driver;
        DROP TABLE season;
    """)
