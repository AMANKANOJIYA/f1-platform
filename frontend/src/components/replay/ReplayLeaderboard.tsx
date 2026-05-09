import { motion, AnimatePresence } from 'framer-motion'
import { getTireColor } from '@/lib/tire-colors'
import { msToLapTime, msToRaceTime } from '@/lib/format'
import type { ReplayDriver } from '@/api/types'
import type { ReplayDerivedState } from '@/hooks/useReplayDerivedState'

interface ReplayLeaderboardProps {
  drivers: ReplayDriver[]
  cursors: Int32Array
  derived: ReplayDerivedState
  onDriverClick: (driverIdx: number) => void
}

function isDnf(finalStatus: string): boolean {
  return finalStatus !== 'Finished' && !finalStatus.startsWith('+')
}

function isLapped(finalStatus: string): boolean {
  return finalStatus.startsWith('+') && finalStatus.includes('Lap')
}

function lappedBadge(finalStatus: string): string {
  // "+1 Lap" → "+1L", "+2 Laps" → "+2L"
  const m = finalStatus.match(/\+(\d+)/)
  return m ? `+${m[1]}L` : '+L'
}

function formatGap(ms: number | null): string {
  if (ms === null) return '—'
  if (ms === 0) return '—'
  if (ms < 60_000) return `+${(ms / 1000).toFixed(1)}`
  return `+${msToRaceTime(ms)}`
}

export function ReplayLeaderboard({
  drivers,
  cursors,
  derived,
  onDriverClick,
}: ReplayLeaderboardProps) {
  // Sort drivers by derived position rank
  const sorted = drivers
    .map((driver, idx) => ({ driver, idx, state: derived.perDriver[idx] }))
    .sort((a, b) => (a.state?.position ?? 99) - (b.state?.position ?? 99))

  return (
    <div
      className="flex flex-col h-full overflow-hidden border-l border-border"
      style={{ background: 'var(--color-surface)', width: 280, minWidth: 280 }}
    >
      <div className="px-3 py-2.5 border-b border-border flex-shrink-0">
        <span className="text-xs font-display font-semibold tracking-wider uppercase text-muted">
          Positions
        </span>
      </div>

      <div className="flex-1 overflow-y-auto">
        <AnimatePresence initial={false}>
          {sorted.map(({ driver, idx, state }) => {
            const statusCode = driver.status[cursors[idx] ?? 0] ?? 0
            const dnf = isDnf(driver.final_status)
            const lapped = isLapped(driver.final_status)
            const lap = state?.currentLapData ?? null

            return (
              <motion.button
                key={driver.driver_id}
                layout
                initial={{ opacity: 0, y: -8 }}
                animate={{ opacity: dnf ? 0.5 : 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.25 }}
                onClick={() => onDriverClick(idx)}
                className="w-full flex items-center gap-2 px-3 py-1.5 border-b border-border/50 hover:bg-surface-2 transition-colors text-left"
              >
                {/* Position */}
                <span className="text-xs font-mono timing-mono text-muted w-4 flex-shrink-0 text-right">
                  {state?.position ?? '—'}
                </span>

                {/* Team stripe */}
                <div
                  className="flex-shrink-0 self-stretch w-1 rounded-full"
                  style={{ background: driver.team_color, minHeight: 24 }}
                />

                {/* DNF badge */}
                {dnf && (
                  <span className="text-[10px] font-mono font-bold px-1 rounded text-white flex-shrink-0"
                    style={{ background: 'var(--color-red-flag)' }}>
                    DNF
                  </span>
                )}

                {/* Code */}
                <span
                  className="font-display font-bold text-sm tracking-wide flex-shrink-0 w-10"
                  style={{ color: driver.team_color }}
                >
                  {driver.code}
                </span>

                {/* Surname + lapped badge */}
                <span className="text-xs text-muted truncate flex-1">
                  {driver.surname}
                  {lapped && (
                    <span className="ml-1 text-[10px] text-muted/60">{lappedBadge(driver.final_status)}</span>
                  )}
                </span>

                {/* Compound dot */}
                {lap?.compound && (
                  <span
                    className="flex-shrink-0 w-2 h-2 rounded-full border border-white/20"
                    style={{ background: getTireColor(lap.compound) }}
                    title={lap.compound}
                  />
                )}

                {/* Last lap time */}
                <span className="flex-shrink-0 text-[10px] font-mono text-muted w-14 text-right">
                  {lap?.lap_time_ms ? msToLapTime(lap.lap_time_ms) : '—'}
                </span>

                {/* Gap */}
                <span className="flex-shrink-0 text-[10px] font-mono text-muted w-12 text-right">
                  {formatGap(lap?.gap_to_leader_at_end_ms ?? null)}
                </span>

                {/* Status icon (off-track / garage) */}
                {statusCode !== 0 && !dnf && (
                  <span className="flex-shrink-0 text-[10px] font-mono text-yellow"
                    title={statusCode === 2 ? 'In Garage' : 'Off Track'}>
                    {statusCode === 2 ? 'P' : '!'}
                  </span>
                )}
              </motion.button>
            )
          })}
        </AnimatePresence>
      </div>
    </div>
  )
}
