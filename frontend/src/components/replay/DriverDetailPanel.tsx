import { useEffect, useCallback } from 'react'
import { motion } from 'framer-motion'
import { X } from 'lucide-react'
import { getTireColor } from '@/lib/tire-colors'
import { msToLapTime, msToRaceTime } from '@/lib/format'
import type { ReplayDriver, ReplayLap } from '@/api/types'
import type { DriverDerivedState } from '@/hooks/useReplayDerivedState'

interface Stint {
  compound: string
  startLap: number
  endLap: number
  laps: number
}

// Scan lap array for compound changes. Skip null compounds — they don't
// mark a real boundary (FastF1 drops compound under SC/VSC periods).
function deriveStints(laps: ReplayLap[]): Stint[] {
  const stints: Stint[] = []
  let currentCompound: string | null = null
  let stintStart = 1

  for (const lap of laps) {
    if (lap.compound === null) continue  // skip null — not a real change

    if (lap.compound !== currentCompound) {
      if (currentCompound !== null) {
        stints.push({
          compound: currentCompound,
          startLap: stintStart,
          endLap: lap.lap_number - 1,
          laps: lap.lap_number - stintStart,
        })
      }
      currentCompound = lap.compound
      stintStart = lap.lap_number
    }
  }

  // Close the final stint
  if (currentCompound !== null && laps.length > 0) {
    const lastLap = laps[laps.length - 1].lap_number
    stints.push({
      compound: currentCompound,
      startLap: stintStart,
      endLap: lastLap,
      laps: lastLap - stintStart + 1,
    })
  }

  return stints
}

function isDnf(finalStatus: string): boolean {
  return finalStatus !== 'Finished' && !finalStatus.startsWith('+')
}

function formatGap(ms: number | null): string {
  if (ms === null) return '—'
  if (ms === 0) return '—'
  if (ms < 60_000) return `+${(ms / 1000).toFixed(3)}`
  return `+${msToRaceTime(ms)}`
}

function formatSector(ms: number | null): string {
  if (ms === null) return '—'
  const s = ms / 1000
  return s.toFixed(3)
}

interface DriverDetailPanelProps {
  driver: ReplayDriver
  derived: DriverDerivedState
  onClose: () => void
}

export function DriverDetailPanel({ driver, derived, onClose }: DriverDetailPanelProps) {
  const stints = deriveStints(driver.laps)
  const dnf = isDnf(driver.final_status)

  // ESC to close
  const handleKeyDown = useCallback((e: KeyboardEvent) => {
    if (e.key === 'Escape') onClose()
  }, [onClose])

  useEffect(() => {
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [handleKeyDown])

  return (
    <motion.div
      key="driver-detail"
      initial={{ x: '100%' }}
      animate={{ x: 0 }}
      exit={{ x: '100%' }}
      transition={{ type: 'tween', duration: 0.2 }}
      className="flex flex-col h-full overflow-hidden border-l border-border"
      style={{ background: 'var(--color-surface)', width: 320, minWidth: 320, flexShrink: 0 }}
    >
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-border flex-shrink-0">
        <div className="flex items-center gap-3">
          {/* Code badge */}
          <span
            className="font-display font-bold text-2xl tracking-wide"
            style={{ color: driver.team_color }}
          >
            {driver.code}
          </span>
          <div className="flex flex-col">
            <span className="text-sm font-semibold">
              {driver.forename} {driver.surname}
            </span>
            <span className="text-xs text-muted capitalize">
              {driver.team_id.replace(/_/g, ' ')}
            </span>
          </div>
        </div>
        <button
          onClick={onClose}
          className="flex items-center justify-center w-7 h-7 rounded hover:bg-surface-2 transition-colors"
          aria-label="Close panel"
        >
          <X className="w-4 h-4 text-muted" />
        </button>
      </div>

      {/* Result summary */}
      <div className="px-4 py-3 border-b border-border flex-shrink-0 flex flex-col gap-1.5 text-xs">
        <div className="flex justify-between">
          <span className="text-muted">Started</span>
          <span className="font-mono">
            {driver.grid_position != null ? `P${driver.grid_position}` : 'Pit lane'}
          </span>
        </div>
        <div className="flex justify-between">
          <span className="text-muted">Finished</span>
          <span className={`font-mono ${dnf ? 'text-red-flag' : ''}`}>
            {driver.final_position != null ? `P${driver.final_position}` : '—'}
            {' '}
            <span className="text-muted">({driver.final_status})</span>
          </span>
        </div>
        <div className="flex justify-between">
          <span className="text-muted">Points</span>
          <span className="font-mono">{driver.final_points}</span>
        </div>
        {driver.fastest_lap_rank != null && (
          <div className="flex justify-between">
            <span className="text-muted">Fastest lap</span>
            <span
              className="font-mono"
              style={driver.fastest_lap_rank === 1 ? { color: 'var(--color-fastest)' } : {}}
            >
              {driver.fastest_lap_rank === 1 ? 'FASTEST LAP' : `P${driver.fastest_lap_rank}`}
            </span>
          </div>
        )}
      </div>

      {/* Stints */}
      {stints.length > 0 && (
        <div className="px-4 py-3 border-b border-border flex-shrink-0">
          <span className="text-xs font-semibold text-muted uppercase tracking-wider">Stints</span>
          <div className="mt-2 flex flex-col gap-1">
            {stints.map((stint, i) => (
              <div key={i} className="flex items-center gap-2 text-xs">
                <span
                  className="w-2.5 h-2.5 rounded-full border border-white/20 flex-shrink-0"
                  style={{ background: getTireColor(stint.compound) }}
                />
                <span className="font-mono text-muted w-6 text-right">{i + 1}.</span>
                <span className="font-mono">{stint.compound}</span>
                <span className="text-muted">
                  L{stint.startLap}–{stint.endLap}
                </span>
                <span className="text-muted ml-auto">({stint.laps} laps)</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Per-lap table */}
      <div className="flex-1 overflow-y-auto min-h-0">
        <table className="w-full text-xs border-collapse">
          <thead className="sticky top-0 z-10" style={{ background: 'var(--color-surface)' }}>
            <tr className="border-b border-border text-muted">
              <th className="text-right px-2 py-1.5 font-mono w-8">Lap</th>
              <th className="text-right px-2 py-1.5 font-mono">Time</th>
              <th className="text-right px-2 py-1.5 font-mono">S1</th>
              <th className="text-right px-2 py-1.5 font-mono">S2</th>
              <th className="text-right px-2 py-1.5 font-mono">S3</th>
              <th className="text-center px-2 py-1.5">Cmpd</th>
              <th className="text-right px-2 py-1.5 font-mono">Age</th>
              <th className="text-right px-2 py-1.5 font-mono">Gap</th>
            </tr>
          </thead>
          <tbody>
            {driver.laps.map((lap) => {
              const isCurrentLap = derived.currentLap === lap.lap_number
              const isPB = lap.is_personal_best

              return (
                <tr
                  key={lap.lap_number}
                  className="border-b border-border/40 hover:bg-surface-2 transition-colors"
                  style={
                    isPB
                      ? { color: 'var(--color-fastest)' }
                      : isCurrentLap
                      ? { background: 'rgba(255,255,255,0.04)' }
                      : {}
                  }
                >
                  <td className="text-right px-2 py-1 font-mono text-muted">{lap.lap_number}</td>
                  <td className="text-right px-2 py-1 font-mono">
                    {lap.lap_time_ms ? msToLapTime(lap.lap_time_ms) : '—'}
                  </td>
                  <td className="text-right px-2 py-1 font-mono text-muted">
                    {formatSector(lap.sector1_ms)}
                  </td>
                  <td className="text-right px-2 py-1 font-mono text-muted">
                    {formatSector(lap.sector2_ms)}
                  </td>
                  <td className="text-right px-2 py-1 font-mono text-muted">
                    {formatSector(lap.sector3_ms)}
                  </td>
                  <td className="text-center px-2 py-1">
                    {lap.compound && (
                      <span
                        className="inline-block w-2 h-2 rounded-full border border-white/20"
                        style={{ background: getTireColor(lap.compound) }}
                        title={lap.compound}
                      />
                    )}
                  </td>
                  <td className="text-right px-2 py-1 font-mono text-muted">
                    {lap.tire_life ?? '—'}
                  </td>
                  <td className="text-right px-2 py-1 font-mono text-muted">
                    {formatGap(lap.gap_to_leader_at_end_ms)}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </motion.div>
  )
}
