import { getTireColor } from '@/lib/tire-colors'
import { msToLapTime, msToRaceTime } from '@/lib/format'
import type { ReplayDriver } from '@/api/types'
import type { DriverDerivedState } from '@/hooks/useReplayDerivedState'

interface CarTooltipProps {
  driver: ReplayDriver
  derived: DriverDerivedState
  mouseX: number
  mouseY: number
}

function formatGap(ms: number | null): string {
  if (ms === null) return '—'
  if (ms === 0) return 'Leader'
  if (ms < 60_000) return `+${(ms / 1000).toFixed(3)}`
  return `+${msToRaceTime(ms)}`
}

export function CarTooltip({ driver, derived, mouseX, mouseY }: CarTooltipProps) {
  const lap = derived.currentLapData
  const totalLaps = driver.laps.length

  // Offset so tooltip doesn't sit directly under the cursor
  const style: React.CSSProperties = {
    position: 'fixed',
    left: mouseX + 16,
    top: mouseY - 8,
    pointerEvents: 'none',
    zIndex: 50,
  }

  return (
    <div
      style={style}
      className="rounded-lg border border-border px-3 py-2 text-xs shadow-lg"
      role="tooltip"
      aria-live="polite"
      aria-atomic="true"
      aria-label={`${driver.code} tooltip`}
      data-driver={driver.driver_id}
    >
      <div style={{ background: 'var(--color-surface-2)' }} className="absolute inset-0 rounded-lg" />
      <div className="relative z-10 flex flex-col gap-1 min-w-[160px]">
        {/* Header */}
        <div className="flex items-center gap-2 pb-1 border-b border-border">
          <span
            className="font-display font-bold text-sm"
            style={{ color: driver.team_color }}
          >
            {driver.code}
          </span>
          <span className="text-muted truncate">
            {driver.forename} {driver.surname}
          </span>
        </div>

        {/* Lap */}
        <div className="flex justify-between gap-4">
          <span className="text-muted">Lap</span>
          <span className="font-mono">
            {derived.currentLap ?? '—'}{totalLaps > 0 ? ` / ${totalLaps}` : ''}
          </span>
        </div>

        {/* Last lap time */}
        <div className="flex justify-between gap-4">
          <span className="text-muted">Last lap</span>
          <span className="font-mono">
            {lap?.lap_time_ms ? msToLapTime(lap.lap_time_ms) : '—'}
          </span>
        </div>

        {/* Compound + tire age */}
        <div className="flex justify-between gap-4 items-center">
          <span className="text-muted">Tyre</span>
          <div className="flex items-center gap-1.5">
            {lap?.compound && (
              <span
                className="inline-block w-2.5 h-2.5 rounded-full border border-white/20"
                style={{ background: getTireColor(lap.compound) }}
              />
            )}
            <span className="font-mono">
              {lap?.compound ?? '—'}
              {lap?.tire_life != null ? ` (L${lap.tire_life})` : ''}
            </span>
          </div>
        </div>

        {/* Gap to leader */}
        <div className="flex justify-between gap-4">
          <span className="text-muted">Gap</span>
          <span className="font-mono">{formatGap(lap?.gap_to_leader_at_end_ms ?? null)}</span>
        </div>
      </div>
    </div>
  )
}
