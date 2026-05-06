# F1 Stats Service — EXPLAIN ANALYZE Query Plans

Generated: 2026-05-05  
Service: `stats` (FastAPI + asyncpg, raw Postgres)  
DB: Postgres 16, schema `stats`, bootstrapped from jtrotman/TracingInsights dataset

---

## Summary

| Query | Index used | Seq Scan on large table? | Execution time |
|---|---|---|---|
| Q1 — `GET /drivers` list | None (865 rows, tiny) | Seq Scan ✓ acceptable | 0.6 ms |
| Q2 — `GET /drivers` count | None (865 rows, tiny) | Seq Scan ✓ acceptable | 0.1 ms |
| Q3 — `GET /drivers/{id}` | `drivers_pkey` | No | 0.035 ms |
| Q4 — driver exists check | `drivers_pkey` (Index Only) | No | 0.051 ms |
| Q5 — driver career results | `idx_results_driver` ✓ | No | 1.4 ms |
| Q6 — `GET /races/{season}` | `races_season_round_unique` ✓ | No | 0.1 ms |
| Q7 — race metadata | `races_pkey` ✓ | No | 0.08 ms |
| Q8 — race result rows | `results_pk` ✓ | No | 0.26 ms |

**No Seq Scan on any large table.** The three Seq Scans that appear are on
`drivers` (865 rows), `circuits` (78 rows), and `teams` (214 rows) — all below
the threshold where an index helps, and all intentional (full-table reads for
reference joins).

---

## Q1 — `GET /drivers` (list, no filters)

```sql
EXPLAIN ANALYZE
SELECT driver_id, forename, surname, nationality, code, permanent_number, url
FROM stats.drivers
WHERE (NULL::text IS NULL OR nationality = NULL)
  AND (NULL::text IS NULL OR (
    surname ILIKE '%' || NULL || '%' OR forename ILIKE '%' || NULL || '%'
  ))
ORDER BY surname, forename
LIMIT 50 OFFSET 0;
```

```
 Limit  (cost=74.38..74.51 rows=50 width=80) (actual time=0.592..0.596 rows=50 loops=1)
   ->  Sort  (cost=74.38..76.55 rows=865 width=80) (actual time=0.591..0.592 rows=50 loops=1)
         Sort Key: surname, forename
         Sort Method: top-N heapsort  Memory: 36kB
         ->  Seq Scan on drivers  (cost=0.00..45.65 rows=865 width=80) (actual time=0.046..0.305 rows=865 loops=1)
 Planning Time: 0.255 ms
 Execution Time: 0.618 ms
```

**Analysis:** Seq Scan on `drivers` (865 rows) is correct — the table is tiny.
Adding an index on `nationality` or `surname` would not improve performance at
this row count; Postgres would still prefer Seq Scan. Acceptable.

---

## Q2 — `GET /drivers` count query

```sql
EXPLAIN ANALYZE
SELECT COUNT(*) FROM stats.drivers
WHERE (NULL::text IS NULL OR nationality = NULL)
  AND (NULL::text IS NULL OR (
    surname ILIKE '%' || NULL || '%' OR forename ILIKE '%' || NULL || '%'
  ));
```

```
 Aggregate  (cost=47.81..47.82 rows=1 width=8) (actual time=0.100..0.100 rows=1 loops=1)
   ->  Seq Scan on drivers  (cost=0.00..45.65 rows=865 width=0) (actual time=0.010..0.073 rows=865 loops=1)
 Planning Time: 0.119 ms
 Execution Time: 0.127 ms
```

**Analysis:** Same rationale as Q1. 0.1 ms.

---

## Q3 — `GET /drivers/{driver_id}` — single driver fetch

```sql
EXPLAIN ANALYZE
SELECT driver_id, forename, surname, dob, nationality, code, permanent_number, url
FROM stats.drivers
WHERE driver_id = 'hamilton';
```

```
 Index Scan using drivers_pkey on drivers
   (cost=0.28..8.29 rows=1 width=84) (actual time=0.018..0.018 rows=1 loops=1)
   Index Cond: ((driver_id)::text = 'hamilton'::text)
 Planning Time: 0.150 ms
 Execution Time: 0.035 ms
```

**Analysis:** `drivers_pkey` (VARCHAR PK on `driver_id`) used. 0.035 ms. ✓

---

## Q4 — `GET /drivers/{driver_id}/results` — driver existence check

```sql
EXPLAIN ANALYZE
SELECT 1 FROM stats.drivers WHERE driver_id = 'hamilton';
```

```
 Index Only Scan using drivers_pkey on drivers
   (cost=0.28..4.29 rows=1 width=4) (actual time=0.036..0.036 rows=1 loops=1)
   Index Cond: (driver_id = 'hamilton'::text)
   Heap Fetches: 0
 Planning Time: 0.107 ms
 Execution Time: 0.051 ms
```

**Analysis:** Index Only Scan — no heap access needed (visibility map covers it).
Heap Fetches: 0. 0.051 ms. ✓

---

## Q5 — `GET /drivers/{driver_id}/results` — career results join

```sql
EXPLAIN ANALYZE
SELECT
    res.race_id, ra.season, ra.round, ra.name AS race_name, ra.race_date,
    ra.circuit_id, c.name AS circuit_name,
    res.team_id, t.name AS team_name,
    res.grid, res.position, res.position_text, res.laps_completed,
    res.points::float, res.status_id,
    res.fastest_lap_time_text, res.fastest_lap_time_ms
FROM stats.results res
JOIN stats.races    ra ON ra.race_id    = res.race_id
JOIN stats.circuits c  ON c.circuit_id  = ra.circuit_id
JOIN stats.teams    t  ON t.team_id     = res.team_id
WHERE res.driver_id = 'hamilton'
  AND (NULL::integer IS NULL OR ra.season = NULL)
ORDER BY ra.race_date, ra.round;
```

```
 Sort  (cost=715.56..716.52 rows=384 width=115) (actual time=1.343..1.353 rows=384 loops=1)
   Sort Key: ra.race_date, ra.round
   Sort Method: quicksort  Memory: 81kB
   ->  Hash Join  (cost=615.23..699.07 rows=384 width=115) (actual time=0.837..1.246 rows=384 loops=1)
         Hash Cond: ((res.team_id)::text = (t.team_id)::text)
         ->  Hash Join  (cost=602.41..684.27 rows=384 width=101) (actual time=0.771..1.117 rows=384 loops=1)
               Hash Cond: ((ra.circuit_id)::text = (c.circuit_id)::text)
               ->  Hash Join  (cost=597.66..678.45 rows=384 width=80) (actual time=0.752..1.054 rows=384 loops=1)
                     Hash Cond: ((ra.race_id)::text = (res.race_id)::text)
                     ->  Seq Scan on races ra  (cost=0.00..77.71 rows=1171 width=46) (...rows=1171 loops=1)
                     ->  Hash  (cost=592.86..592.86 rows=384 width=42) (actual time=0.673..0.673 rows=384 loops=1)
                           ->  Bitmap Heap Scan on results res
                                 Recheck Cond: ((driver_id)::text = 'hamilton'::text)
                                 ->  Bitmap Index Scan on idx_results_driver
                                       Index Cond: ((driver_id)::text = 'hamilton'::text)
               ->  Hash  (cost=3.78..3.78 rows=78 width=29) (...rows=78 loops=1)
                     ->  Seq Scan on circuits c  ...
         ->  Hash  (cost=10.14..10.14 rows=214 width=17) (...rows=214 loops=1)
               ->  Seq Scan on teams t  ...
 Planning Time: 0.896 ms
 Execution Time: 1.418 ms
```

**Analysis:**
- `idx_results_driver` used via Bitmap Index Scan to pull Hamilton's 384 results ✓
- `races` (1171 rows): Seq Scan is correct — it's a small table being hash-joined
- `circuits` (78 rows) and `teams` (214 rows): Seq Scan correct, tiny tables
- No Seq Scan on the large `results` table (27k rows) — index applied first ✓
- Total: 1.4 ms for 384 rows with 3 joins.

---

## Q6 — `GET /races/{season}` — races for a season

```sql
EXPLAIN ANALYZE
SELECT r.race_id, r.season, r.round, r.name, r.race_date,
       r.circuit_id, c.name AS circuit_name, c.country AS circuit_country
FROM stats.races r
JOIN stats.circuits c ON c.circuit_id = r.circuit_id
WHERE r.season = 2008
ORDER BY r.round;
```

```
 Sort  (cost=50.19..50.23 rows=18 width=74) (actual time=0.073..0.075 rows=18 loops=1)
   Sort Key: r.round
   ->  Hash Join  (cost=9.17..49.81 rows=18 width=74) (actual time=0.046..0.051 rows=18 loops=1)
         Hash Cond: ((r.circuit_id)::text = (c.circuit_id)::text)
         ->  Bitmap Heap Scan on races r
               Recheck Cond: (season = 2008)
               ->  Bitmap Index Scan on races_season_round_unique
                     Index Cond: (season = 2008)
         ->  Hash  (cost=3.78..3.78 rows=78 width=36) (actual time=0.027..0.027 rows=78 loops=1)
               ->  Seq Scan on circuits c  ...
 Planning Time: 0.391 ms
 Execution Time: 0.107 ms
```

**Analysis:** `races_season_round_unique` (the UNIQUE constraint on `(season, round)`)
used as a composite index — its leading column `season` matches the WHERE clause. ✓
Circuits: Seq Scan correct (78 rows). 0.1 ms.

---

## Q7 — `GET /races/{race_id}/results` — race metadata

```sql
EXPLAIN ANALYZE
SELECT r.race_id, r.season, r.round, r.name, r.race_date,
       r.circuit_id, c.name AS circuit_name, c.country AS circuit_country
FROM stats.races r
JOIN stats.circuits c ON c.circuit_id = r.circuit_id
WHERE r.race_id = '2008_09';
```

```
 Hash Join  (cost=8.31..12.30 rows=1 width=74) (actual time=0.037..0.049 rows=1 loops=1)
   Hash Cond: ((c.circuit_id)::text = (r.circuit_id)::text)
   ->  Seq Scan on circuits c  (cost=0.00..3.78 rows=78 width=36) (actual time=0.003..0.011 rows=78 loops=1)
   ->  Hash  (cost=8.29..8.29 rows=1 width=46) (actual time=0.018..0.018 rows=1 loops=1)
         ->  Index Scan using races_pkey on races r
               Index Cond: ((race_id)::text = '2008_09'::text)
 Planning Time: 0.377 ms
 Execution Time: 0.082 ms
```

**Analysis:** `races_pkey` used for the race lookup. 0.08 ms. ✓

---

## Q8 — `GET /races/{race_id}/results` — full result rows

```sql
EXPLAIN ANALYZE
SELECT res.driver_id, d.forename, d.surname,
       res.team_id, t.name AS team_name,
       res.grid, res.position, res.position_text, res.position_order,
       res.laps_completed, res.points::float, res.status_id,
       res.fastest_lap_time_text
FROM stats.results res
JOIN stats.drivers d ON d.driver_id = res.driver_id
JOIN stats.teams   t ON t.team_id   = res.team_id
WHERE res.race_id = '2008_09'
ORDER BY res.position_order;
```

```
 Sort  (cost=145.29..145.35 rows=23 width=67) (actual time=0.215..0.216 rows=20 loops=1)
   Sort Key: res.position_order
   ->  Hash Join  (cost=96.72..144.77 rows=23 width=67) (actual time=0.087..0.197 rows=20 loops=1)
         Hash Cond: ((res.team_id)::text = (t.team_id)::text)
         ->  Hash Join  (cost=83.91..131.84 rows=23 width=53) (actual time=0.035..0.140 rows=20 loops=1)
               Hash Cond: ((d.driver_id)::text = (res.driver_id)::text)
               ->  Seq Scan on drivers d  (cost=0.00..45.65 rows=865 width=21) (...)
               ->  Hash  (cost=83.62..83.62 rows=23 width=40) (actual time=0.020..0.021 rows=20 loops=1)
                     ->  Bitmap Heap Scan on results res
                           Recheck Cond: ((race_id)::text = '2008_09'::text)
                           ->  Bitmap Index Scan on results_pk
                                 Index Cond: ((race_id)::text = '2008_09'::text)
         ->  Hash  (cost=10.14..10.14 rows=214 width=17) (actual time=0.044..0.044 rows=214 loops=1)
               ->  Seq Scan on teams t  ...
 Planning Time: 0.578 ms
 Execution Time: 0.255 ms
```

**Analysis:** `results_pk` (composite PK on `(race_id, driver_id)`) used via Bitmap
Index Scan — the leading column `race_id` matches the WHERE clause. ✓
No Seq Scan on `results` (27k rows). Drivers (865) and teams (214) are tiny.
0.26 ms.

---

## Index inventory (all indexes referenced above)

| Index | Table | Columns | Created by |
|---|---|---|---|
| `drivers_pkey` | `stats.drivers` | `driver_id` | PRIMARY KEY |
| `results_pk` | `stats.results` | `(race_id, driver_id)` | PRIMARY KEY |
| `idx_results_driver` | `stats.results` | `driver_id` | Explicit (FK not auto-indexed) |
| `races_pkey` | `stats.races` | `race_id` | PRIMARY KEY |
| `races_season_round_unique` | `stats.races` | `(season, round)` | UNIQUE constraint |

All five indexes are used. No missing indexes surfaced. The only Seq Scans are
on reference tables with < 1200 rows where sequential access is faster than
index lookup.
