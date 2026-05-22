-- F1 Backfill Progress Monitor
-- Usage: docker compose exec postgres psql -U f1 -d f1 -f /dev/stdin < scripts/monitor_backfill.sql
-- Or:    make psql   then paste this in

\echo '===== BACKFILL PROGRESS BY SEASON ====='

WITH seasons AS (
    SELECT generate_series(2018, 2026) AS season
),
targets AS (
    SELECT season, COUNT(*) AS total_races
    FROM stats.races
    WHERE race_date < CURRENT_DATE
    GROUP BY season
),
laps AS (
    SELECT LEFT(race_id, 4)::int AS season, COUNT(DISTINCT race_id) AS races
    FROM stats.lap_times GROUP BY 1
),
weather AS (
    SELECT LEFT(race_id, 4)::int AS season, COUNT(DISTINCT race_id) AS races
    FROM stats.weather GROUP BY 1
),
pits AS (
    SELECT LEFT(race_id, 4)::int AS season, COUNT(DISTINCT race_id) AS races
    FROM stats.pit_stops GROUP BY 1
),
pos AS (
    SELECT LEFT(race_id, 4)::int AS season, COUNT(DISTINCT race_id) AS races
    FROM stats.position_samples GROUP BY 1
)
SELECT
    s.season,
    COALESCE(t.total_races, 0)  AS target,
    COALESCE(l.races, 0)        AS laps,
    COALESCE(w.races, 0)        AS weather,
    COALESCE(p.races, 0)        AS pits,
    COALESCE(po.races, 0)       AS positions,
    CASE
        WHEN COALESCE(t.total_races, 0) = 0 THEN '—'
        WHEN COALESCE(l.races,0) >= t.total_races
         AND COALESCE(po.races,0) >= t.total_races THEN 'DONE'
        ELSE ROUND(
            (COALESCE(l.races,0) + COALESCE(po.races,0))::numeric
            / (t.total_races * 2) * 100
        ) || '%'
    END AS progress
FROM seasons s
LEFT JOIN targets t  ON t.season = s.season
LEFT JOIN laps l     ON l.season = s.season
LEFT JOIN weather w  ON w.season = s.season
LEFT JOIN pits p     ON p.season = s.season
LEFT JOIN pos po     ON po.season = s.season
ORDER BY s.season;

\echo ''
\echo '===== TABLE TOTALS ====='

SELECT
    'lap_times'        AS table_name, COUNT(DISTINCT race_id) AS races, COUNT(*) AS rows FROM stats.lap_times
UNION ALL SELECT
    'weather',         COUNT(DISTINCT race_id), COUNT(*) FROM stats.weather
UNION ALL SELECT
    'pit_stops',       COUNT(DISTINCT race_id), COUNT(*) FROM stats.pit_stops
UNION ALL SELECT
    'position_samples', COUNT(DISTINCT race_id), COUNT(*) FROM stats.position_samples
ORDER BY 1;

\echo ''
\echo '===== LATEST INGESTED RACE ====='

SELECT race_id, COUNT(*) AS rows
FROM stats.lap_times
GROUP BY race_id
ORDER BY race_id DESC
LIMIT 1;
