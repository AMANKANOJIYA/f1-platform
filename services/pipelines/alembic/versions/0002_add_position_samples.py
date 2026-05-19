"""Add position_samples and circuit_layouts tables for Race Replay (M2.5)

Status enum stored as SMALLINT in position_samples.status (denormalized for
compact storage — ~430k rows per race × 20 drivers):
    0 = 'OnTrack'
    1 = 'OffTrack'
    2 = 'InGarage'

Revision ID: 0002
Revises: 0001
Create Date: 2026-05-08
"""

from __future__ import annotations

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. Position samples — ~430k rows per race, ~20 drivers × ~21k samples.
    #    Composite PK on (race_id, driver_id, sample_at_ms) guarantees uniqueness
    #    and serves the primary read pattern: all samples for a race ordered by
    #    sample_at_ms. The explicit index on (race_id, sample_at_ms) supports
    #    range queries / time-window lookups without a driver_id constraint.
    # -------------------------------------------------------------------------
    op.execute("""
        CREATE TABLE IF NOT EXISTS stats.position_samples (
            race_id      VARCHAR(10)  NOT NULL,
            driver_id    VARCHAR(20)  NOT NULL,
            sample_at_ms INTEGER      NOT NULL,
            x_dm         INTEGER      NOT NULL,
            y_dm         INTEGER      NOT NULL,
            status       SMALLINT     NOT NULL,

            CONSTRAINT position_samples_pk
                PRIMARY KEY (race_id, driver_id, sample_at_ms),

            CONSTRAINT pos_samples_race_fk
                FOREIGN KEY (race_id) REFERENCES stats.races(race_id)
                ON DELETE CASCADE ON UPDATE CASCADE,

            CONSTRAINT pos_samples_driver_fk
                FOREIGN KEY (driver_id) REFERENCES stats.drivers(driver_id)
                ON DELETE RESTRICT ON UPDATE CASCADE
        )
    """)

    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_pos_samples_race
        ON stats.position_samples (race_id, sample_at_ms)
    """)

    # -------------------------------------------------------------------------
    # 2. Circuit layouts — one row per circuit, populated on first ingest.
    #    ON CONFLICT DO NOTHING ensures the first race we ingest for a circuit
    #    wins; subsequent races don't overwrite (layouts don't change between
    #    years). centerline_points: [[x_dm, y_dm], ...] after Douglas-Peucker
    #    simplification (epsilon=5 dm). bounding_box: {min_x, max_x, min_y, max_y}.
    # -------------------------------------------------------------------------
    op.execute("""
        CREATE TABLE IF NOT EXISTS stats.circuit_layouts (
            circuit_id         VARCHAR(30)  PRIMARY KEY,
            race_id_source     VARCHAR(10)  NOT NULL,
            centerline_points  JSONB        NOT NULL,
            bounding_box       JSONB        NOT NULL,

            CONSTRAINT circuit_layouts_circuit_fk
                FOREIGN KEY (circuit_id) REFERENCES stats.circuits(circuit_id),

            CONSTRAINT circuit_layouts_race_fk
                FOREIGN KEY (race_id_source) REFERENCES stats.races(race_id)
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS stats.circuit_layouts")
    op.execute("DROP INDEX IF EXISTS idx_pos_samples_race")
    op.execute("DROP TABLE IF EXISTS stats.position_samples")
