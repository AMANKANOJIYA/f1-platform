"""Create predict schema, model registry, prediction log, feature store tables, training runs (M3)

Revision ID: 0003
Revises: 0002
Create Date: 2026-05-20
"""

from __future__ import annotations

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -----------------------------------------------------------------
    # 1. predict schema
    # -----------------------------------------------------------------
    op.execute("CREATE SCHEMA IF NOT EXISTS predict")

    # -----------------------------------------------------------------
    # 2. Model registry — one row per (model_name, version)
    # -----------------------------------------------------------------
    op.execute("""
        CREATE TABLE predict.model_metadata (
            model_name       VARCHAR(50)   NOT NULL,
            version          VARCHAR(50)   NOT NULL,
            artifact_path    VARCHAR(200)  NOT NULL,
            is_active        BOOLEAN       NOT NULL DEFAULT FALSE,
            trained_at_ms    BIGINT        NOT NULL,
            metrics_json     JSONB         NOT NULL DEFAULT '{}'::jsonb,
            feature_schema   JSONB         NOT NULL DEFAULT '[]'::jsonb,
            hyperparameters  JSONB         NOT NULL DEFAULT '{}'::jsonb,
            notes            TEXT,
            PRIMARY KEY (model_name, version)
        )
    """)

    op.execute("""
        CREATE UNIQUE INDEX idx_one_active_per_model
            ON predict.model_metadata (model_name)
            WHERE is_active = TRUE
    """)

    # -----------------------------------------------------------------
    # 3. Prediction log
    # -----------------------------------------------------------------
    op.execute("""
        CREATE TABLE predict.prediction_log (
            request_id       VARCHAR(40)   PRIMARY KEY,
            endpoint         VARCHAR(50)   NOT NULL,
            request_body     JSONB         NOT NULL,
            response_body    JSONB         NOT NULL,
            model_version    VARCHAR(50),
            latency_ms       INTEGER       NOT NULL,
            cached           BOOLEAN       NOT NULL,
            predicted_at_ms  BIGINT        NOT NULL
        )
    """)

    op.execute("""
        CREATE INDEX idx_pred_log_endpoint_time
            ON predict.prediction_log (endpoint, predicted_at_ms DESC)
    """)

    # -----------------------------------------------------------------
    # 4. Feature store — pipelines schema
    # -----------------------------------------------------------------
    op.execute("""
        CREATE TABLE pipelines.feature_driver_circuit (
            driver_id              VARCHAR(20)  NOT NULL,
            circuit_id             VARCHAR(30)  NOT NULL,
            median_lap_dry_ms      BIGINT,
            median_lap_wet_ms      BIGINT,
            fastest_lap_ms         BIGINT,
            career_races_here      INTEGER      NOT NULL DEFAULT 0,
            career_wins_here       INTEGER      NOT NULL DEFAULT 0,
            career_podiums_here    INTEGER      NOT NULL DEFAULT 0,
            computed_at_ms         BIGINT       NOT NULL,
            PRIMARY KEY (driver_id, circuit_id),
            FOREIGN KEY (driver_id)  REFERENCES stats.drivers(driver_id),
            FOREIGN KEY (circuit_id) REFERENCES stats.circuits(circuit_id)
        )
    """)

    op.execute("""
        CREATE TABLE pipelines.feature_driver_circuit_compound (
            driver_id                  VARCHAR(20)  NOT NULL,
            circuit_id                 VARCHAR(30)  NOT NULL,
            compound                   VARCHAR(20)  NOT NULL,
            median_lap_at_age_0_ms     BIGINT,
            median_lap_at_age_5_ms     BIGINT,
            median_lap_at_age_10_ms    BIGINT,
            median_lap_at_age_20_ms    BIGINT,
            degradation_per_lap_ms     INTEGER,
            sample_count               INTEGER      NOT NULL DEFAULT 0,
            computed_at_ms             BIGINT       NOT NULL,
            PRIMARY KEY (driver_id, circuit_id, compound)
        )
    """)

    op.execute("""
        CREATE TABLE pipelines.feature_circuit_season (
            circuit_id                  VARCHAR(30)  NOT NULL,
            season                      INTEGER      NOT NULL,
            field_median_lap_dry_ms     BIGINT,
            field_p10_lap_dry_ms        BIGINT,
            field_p90_lap_dry_ms        BIGINT,
            typical_race_distance_laps  INTEGER,
            computed_at_ms              BIGINT       NOT NULL,
            PRIMARY KEY (circuit_id, season)
        )
    """)

    op.execute("""
        CREATE TABLE pipelines.feature_driver_form (
            driver_id                     VARCHAR(20)  NOT NULL,
            as_of_race_id                 VARCHAR(10)  NOT NULL,
            recent_3_race_avg_position    REAL,
            recent_3_race_finish_rate     REAL,
            championship_position         INTEGER,
            computed_at_ms                BIGINT       NOT NULL,
            PRIMARY KEY (driver_id, as_of_race_id),
            FOREIGN KEY (driver_id)      REFERENCES stats.drivers(driver_id),
            FOREIGN KEY (as_of_race_id)  REFERENCES stats.races(race_id)
        )
    """)

    # -----------------------------------------------------------------
    # 5. Training runs log
    # -----------------------------------------------------------------
    op.execute("""
        CREATE TABLE pipelines.training_runs (
            run_id           VARCHAR(40)   PRIMARY KEY,
            job_name         VARCHAR(50)   NOT NULL,
            started_at_ms    BIGINT        NOT NULL,
            completed_at_ms  BIGINT,
            status           VARCHAR(20)   NOT NULL,
            metrics_json     JSONB,
            error_message    TEXT,
            output_version   VARCHAR(50),
            promoted         BOOLEAN       NOT NULL DEFAULT FALSE,

            CONSTRAINT training_runs_status_valid
                CHECK (status IN ('running', 'success', 'failed'))
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS pipelines.training_runs")
    op.execute("DROP TABLE IF EXISTS pipelines.feature_driver_form")
    op.execute("DROP TABLE IF EXISTS pipelines.feature_circuit_season")
    op.execute("DROP TABLE IF EXISTS pipelines.feature_driver_circuit_compound")
    op.execute("DROP TABLE IF EXISTS pipelines.feature_driver_circuit")
    op.execute("DROP TABLE IF EXISTS predict.prediction_log")
    op.execute("DROP TABLE IF EXISTS predict.model_metadata")
    op.execute("DROP SCHEMA IF EXISTS predict")
