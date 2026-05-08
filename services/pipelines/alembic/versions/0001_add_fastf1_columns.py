"""Add FastF1 columns to lap_times; create weather and data_source_state tables

Revision ID: 0001
Revises:
Create Date: 2026-05-08
"""

from __future__ import annotations

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. Extend stats.lap_times with FastF1 enrichment columns.
    #    ADD COLUMN IF NOT EXISTS is safe to re-run (idempotent).
    # -------------------------------------------------------------------------
    op.execute("""
        ALTER TABLE stats.lap_times
            ADD COLUMN IF NOT EXISTS compound         VARCHAR(20),
            ADD COLUMN IF NOT EXISTS tire_life        SMALLINT,
            ADD COLUMN IF NOT EXISTS is_personal_best BOOLEAN,
            ADD COLUMN IF NOT EXISTS sector1_ms       INTEGER,
            ADD COLUMN IF NOT EXISTS sector2_ms       INTEGER,
            ADD COLUMN IF NOT EXISTS sector3_ms       INTEGER,
            ADD COLUMN IF NOT EXISTS speed_i1         NUMERIC(6,2),
            ADD COLUMN IF NOT EXISTS speed_i2         NUMERIC(6,2),
            ADD COLUMN IF NOT EXISTS speed_fl         NUMERIC(6,2),
            ADD COLUMN IF NOT EXISTS speed_st         NUMERIC(6,2)
    """)

    # -------------------------------------------------------------------------
    # 2. Weather samples (~1/min per session).
    #    PK: (race_id, session_type, sample_at_ms) — unique per sample.
    # -------------------------------------------------------------------------
    op.execute("""
        CREATE TABLE IF NOT EXISTS stats.weather (
            race_id        VARCHAR(10)  NOT NULL,
            session_type   VARCHAR(10)  NOT NULL,
            sample_at_ms   BIGINT       NOT NULL,
            air_temp_c     NUMERIC(5,2),
            track_temp_c   NUMERIC(5,2),
            humidity       NUMERIC(5,2),
            pressure       NUMERIC(7,2),
            wind_speed     NUMERIC(5,2),
            wind_direction SMALLINT,
            rainfall       BOOLEAN,

            CONSTRAINT weather_pk PRIMARY KEY (race_id, session_type, sample_at_ms),

            CONSTRAINT weather_race_fk
                FOREIGN KEY (race_id) REFERENCES stats.races(race_id)
                ON DELETE CASCADE ON UPDATE CASCADE
        )
    """)

    # -------------------------------------------------------------------------
    # 3. Watermark table — tracks last successfully ingested race per source.
    # -------------------------------------------------------------------------
    op.execute("""
        CREATE TABLE IF NOT EXISTS pipelines.data_source_state (
            source                 VARCHAR(40)  PRIMARY KEY,
            last_ingested_race_id  VARCHAR(10),
            last_ingested_at_ms    BIGINT       NOT NULL
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS pipelines.data_source_state")
    op.execute("DROP TABLE IF EXISTS stats.weather")

    op.execute("""
        ALTER TABLE stats.lap_times
            DROP COLUMN IF EXISTS compound,
            DROP COLUMN IF EXISTS tire_life,
            DROP COLUMN IF EXISTS is_personal_best,
            DROP COLUMN IF EXISTS sector1_ms,
            DROP COLUMN IF EXISTS sector2_ms,
            DROP COLUMN IF EXISTS sector3_ms,
            DROP COLUMN IF EXISTS speed_i1,
            DROP COLUMN IF EXISTS speed_i2,
            DROP COLUMN IF EXISTS speed_fl,
            DROP COLUMN IF EXISTS speed_st
    """)
