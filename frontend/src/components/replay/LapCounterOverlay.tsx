import type { ReplayDerivedState } from '@/hooks/useReplayDerivedState'
import type { ReplayDriver } from '@/api/types'

interface LapCounterOverlayProps {
  drivers: ReplayDriver[]
  derived: ReplayDerivedState
}

export function LapCounterOverlay({ drivers, derived }: LapCounterOverlayProps) {
  const totalLaps = Math.max(...drivers.map((d) => d.laps.length), 0)
  if (totalLaps === 0) return null

  // Leader = driver with final_position=1, or fastest_lap_rank=1, or first driver
  let leaderIdx = drivers.findIndex((d) => d.final_position === 1)
  if (leaderIdx < 0) leaderIdx = drivers.findIndex((d) => d.fastest_lap_rank === 1)
  if (leaderIdx < 0) leaderIdx = 0

  const currentLap = derived.perDriver[leaderIdx]?.currentLap ?? 0

  return (
    <div
      className="absolute z-10 select-none pointer-events-none"
      style={{ top: 24, right: 32 }}
    >
      <div
        style={{
          fontFamily: '"Titillium Web", sans-serif',
          fontSize: 64,
          fontWeight: 700,
          lineHeight: 1,
          color: 'var(--color-text)',
          textShadow: '0 2px 8px rgba(0,0,0,0.7), 0 0px 2px rgba(0,0,0,0.9)',
          textAlign: 'right',
        }}
      >
        {currentLap} / {totalLaps}
      </div>
      <div
        style={{
          fontFamily: 'Inter, sans-serif',
          fontSize: 12,
          fontWeight: 500,
          color: 'var(--color-muted)',
          letterSpacing: '0.15em',
          textAlign: 'right',
          marginTop: 2,
        }}
      >
        LAP
      </div>
    </div>
  )
}
