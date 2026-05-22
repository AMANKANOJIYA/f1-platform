#!/bin/bash
# Full sequential backfill: laps+weather+pits for all seasons, then positions.
# Handles FastF1 500 calls/hour rate limit — auto-waits and retries.
# Polls ingestion_runs table for job completion.
# Safe to re-run: skips races already in the DB.
# Usage: ./scripts/backfill_all.sh [SEASONS]
# Requires: docker compose services running, postgres bootstrapped.

set -euo pipefail

PIPELINES_URL="http://localhost:8002"
SEASONS="${1:-2018 2019 2020 2021 2022 2023 2024 2025 2026}"
POLL_INTERVAL=15
STALL_TIMEOUT=1800
RATE_LIMIT_WAIT=3660  # 61 minutes to be safe

PSQL="docker compose exec -T postgres psql -U f1 -d f1 -tAq"

# ── helpers ──────────────────────────────────────────────────────────────

trigger_job() {
    local job="$1"
    local payload="$2"
    local run_id=""
    local attempts=0
    local max_attempts=20

    while [ -z "$run_id" ] && [ "$attempts" -lt "$max_attempts" ]; do
        attempts=$((attempts + 1))
        local resp
        resp=$(curl -s --max-time 10 -X POST "$PIPELINES_URL/jobs/$job/trigger" \
            -H 'Content-Type: application/json' \
            -d "$payload" 2>/dev/null || echo "")

        if [ -n "$resp" ]; then
            run_id=$(echo "$resp" | python3 -c "import sys,json; print(json.load(sys.stdin).get('run_id',''))" 2>/dev/null || echo "")
        fi

        if [ -z "$run_id" ]; then
            echo -n "."
            sleep 15
        fi
    done

    if [ -z "$run_id" ]; then
        echo " FAILED to trigger after $max_attempts attempts"
        return 1
    fi

    echo "$run_id"
}

# Returns: 0=success, 1=failed, 2=rate-limited
wait_for_job() {
    local run_id="$1"
    local label="$2"
    local elapsed=0

    echo -n "  Waiting for $label: "

    while true; do
        local status
        status=$($PSQL -c "SELECT status FROM pipelines.ingestion_runs WHERE run_id = '$run_id';" 2>/dev/null | tr -d ' ')

        if [ "$status" = "success" ]; then
            local rows
            rows=$($PSQL -c "SELECT COALESCE(rows_loaded, 0) FROM pipelines.ingestion_runs WHERE run_id = '$run_id';" 2>/dev/null | tr -d ' ')
            echo " DONE ($rows rows, ${elapsed}s)"

            if docker compose logs --tail=100 pipelines 2>/dev/null | grep -q "500 calls/h"; then
                echo "  >> Rate limit was hit during this job (some races skipped)"
                return 2
            fi
            return 0
        elif [ "$status" = "failed" ]; then
            local err
            err=$($PSQL -c "SELECT LEFT(COALESCE(error_message,'unknown'), 200) FROM pipelines.ingestion_runs WHERE run_id = '$run_id';" 2>/dev/null)
            echo " FAILED (${elapsed}s) — $err"
            if echo "$err" | grep -q "500 calls"; then
                return 2
            fi
            return 1
        fi

        if [ "$elapsed" -ge "$STALL_TIMEOUT" ]; then
            echo " TIMEOUT after ${elapsed}s"
            return 1
        fi

        sleep "$POLL_INTERVAL"
        elapsed=$((elapsed + POLL_INTERVAL))
        echo -n "."
    done
}

wait_for_rate_limit_reset() {
    local resume_time
    resume_time=$(date -v+61M '+%H:%M' 2>/dev/null || date -d '+61 minutes' '+%H:%M' 2>/dev/null || echo "~1 hour")
    echo ""
    echo "  ============================================"
    echo "  RATE LIMITED — 500 calls/hour exhausted"
    echo "  Waiting 61 minutes. Will resume at $resume_time"
    echo "  (Ctrl+C safe — re-run picks up where it left off)"
    echo "  ============================================"

    local waited=0
    while [ "$waited" -lt "$RATE_LIMIT_WAIT" ]; do
        sleep 60
        waited=$((waited + 60))
        local remaining=$(( (RATE_LIMIT_WAIT - waited) / 60 ))
        if [ $((waited % 300)) -eq 0 ]; then
            echo "  ... ${remaining} minutes remaining"
        fi
    done

    echo "  Rate limit reset. Resuming..."
    echo ""
}

count_by_table() {
    local table="$1"
    local season="$2"
    $PSQL -c "SELECT COUNT(DISTINCT race_id) FROM stats.$table WHERE race_id LIKE '${season}_%';" 2>/dev/null | tr -d ' '
}

count_total_races() {
    local season="$1"
    $PSQL -c "SELECT COUNT(*) FROM stats.races WHERE season = ${season} AND race_date < CURRENT_DATE;" 2>/dev/null | tr -d ' '
}

print_status() {
    echo ""
    echo "  ┌──────────┬────────┬──────┬─────────┬──────┬───────────┐"
    echo "  │  Season  │ Target │ Laps │ Weather │ Pits │ Positions │"
    echo "  ├──────────┼────────┼──────┼─────────┼──────┼───────────┤"
    for s in $SEASONS; do
        local t=$(count_total_races "$s")
        local l=$(count_by_table "lap_times" "$s")
        local w=$(count_by_table "weather" "$s")
        local p=$(count_by_table "pit_stops" "$s")
        local po=$(count_by_table "position_samples" "$s")
        printf "  │  %-6s  │  %4s  │ %4s │  %5s  │ %4s │   %5s   │\n" "$s" "$t" "$l" "$w" "$p" "$po"
    done
    echo "  └──────────┴────────┴──────┴─────────┴──────┴───────────┘"
    echo ""
}

needs_work() {
    local table="$1"
    local season="$2"
    local total
    total=$(count_total_races "$season")
    local existing
    existing=$(count_by_table "$table" "$season")
    [ "$total" -gt 0 ] 2>/dev/null && [ "$existing" -lt "$total" ] 2>/dev/null
}

anything_left() {
    for season in $SEASONS; do
        if needs_work "lap_times" "$season" || needs_work "position_samples" "$season"; then
            return 0
        fi
    done
    return 1
}

run_phase() {
    local phase_name="$1"
    local table="$2"
    local job="$3"
    local rate_limited=0

    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo "  $phase_name"
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo ""

    for season in $SEASONS; do
        local total
        total=$(count_total_races "$season")
        local existing
        existing=$(count_by_table "$table" "$season")

        if [ "$total" -eq 0 ] 2>/dev/null; then
            echo "[$season] No past races — skipping."
            continue
        fi

        if [ "$existing" -ge "$total" ] 2>/dev/null; then
            echo "[$season] Complete ($existing/$total) — skipping."
            continue
        fi

        echo -n "[$season] Triggering ($existing/$total done)... "
        local run_id
        run_id=$(trigger_job "$job" "{\"params\":{\"season\":$season}}")
        if [ $? -ne 0 ]; then continue; fi
        echo "triggered"

        wait_for_job "$run_id" "$season"
        local result=$?

        if [ "$result" -eq 2 ]; then
            rate_limited=1
            break  # stop this phase, will retry in next loop
        fi
    done

    return $rate_limited
}

# ── main ─────────────────────────────────────────────────────────────────

echo "╔═══════════════════════════════════════════════════╗"
echo "║       F1 Platform — Full Data Backfill           ║"
echo "║  Seasons: $(printf '%-38s' "$SEASONS")║"
echo "║  Rate limit: auto-pauses and retries until done  ║"
echo "╚═══════════════════════════════════════════════════╝"
echo ""

print_status

pass=1

while anything_left; do
    echo "======== Pass $pass $(date '+%H:%M:%S') ========"
    echo ""

    # Phase 1: Laps
    run_phase "PHASE 1: Laps / Weather / Pit Stops" "lap_times" "backfill_fastf1_historical"
    if [ $? -eq 1 ]; then
        wait_for_rate_limit_reset
        pass=$((pass + 1))
        continue
    fi

    echo ""

    # Phase 2: Positions
    run_phase "PHASE 2: Position Samples" "position_samples" "fastf1_positions_ingest"
    if [ $? -eq 1 ]; then
        wait_for_rate_limit_reset
        pass=$((pass + 1))
        continue
    fi

    pass=$((pass + 1))
done

# ── Summary ──

echo ""
echo "╔═══════════════════════════════════════════════════╗"
echo "║          ALL DATA LOADED SUCCESSFULLY             ║"
echo "╚═══════════════════════════════════════════════════╝"

print_status

$PSQL -c "
SELECT 'lap_times' as tbl, COUNT(DISTINCT race_id) as races, COUNT(*) as rows FROM stats.lap_times
UNION ALL
SELECT 'weather', COUNT(DISTINCT race_id), COUNT(*) FROM stats.weather
UNION ALL
SELECT 'pit_stops', COUNT(DISTINCT race_id), COUNT(*) FROM stats.pit_stops
UNION ALL
SELECT 'position_samples', COUNT(DISTINCT race_id), COUNT(*) FROM stats.position_samples
ORDER BY 1;"
