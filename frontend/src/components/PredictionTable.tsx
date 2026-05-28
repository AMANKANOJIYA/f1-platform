import { motion } from 'framer-motion'
import { getTeamColor } from '@/lib/team-colors'
import { msToLapTime, msToRaceTime } from '@/lib/format'
import { DriverCodeBadge } from './DriverCodeBadge'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/Table'
import type { PredictionEntry } from '@/api/predictions'

const STAGGER_MS = 50
const STAGGER_CAP_MS = 800

interface PredictionTableProps {
  entries: PredictionEntry[]
  driverMeta?: Record<string, { surname: string; team_id: string }>
}

function formatGapMs(ms: number): string {
  if (ms === 0) return '—'
  const sec = ms / 1000
  if (sec < 60) return `+${sec.toFixed(1)}s`
  const min = Math.floor(sec / 60)
  const rem = sec % 60
  return `+${min}:${rem.toFixed(1).padStart(4, '0')}`
}

export function PredictionTable({ entries, driverMeta }: PredictionTableProps) {
  return (
    <div className="rounded-lg border border-border overflow-hidden">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-10 text-right">Pos</TableHead>
            <TableHead className="w-2 p-0" />
            <TableHead className="w-20">Driver</TableHead>
            <TableHead className="hidden md:table-cell">Team</TableHead>
            <TableHead className="hidden lg:table-cell w-12 text-right">Grid</TableHead>
            <TableHead className="text-right">Predicted Time</TableHead>
            <TableHead className="hidden sm:table-cell text-right">Gap</TableHead>
            <TableHead className="hidden xl:table-cell text-right">Avg Lap</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {entries.map((entry, index) => {
            const delayMs = Math.min(index * STAGGER_MS, STAGGER_CAP_MS)
            const meta = driverMeta?.[entry.driver_id]
            const parts = entry.driver_id.split('_')
            const surname = meta?.surname ?? parts[parts.length - 1]
            const teamId = meta?.team_id ?? ''
            const teamColor = getTeamColor(teamId)

            return (
              <motion.tr
                key={entry.driver_id}
                initial={{ opacity: 0, x: -4 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.25, delay: delayMs / 1000, ease: 'easeOut' }}
                className="border-b border-border transition-colors hover:bg-surface-2/50"
              >
                <TableCell className="text-right timing-mono font-bold text-sm w-10 pr-2">
                  {entry.position}
                </TableCell>

                <TableCell className="w-2 p-0 py-0">
                  <div
                    style={{ width: '4px', backgroundColor: teamColor }}
                    className="h-full min-h-[36px] rounded-sm"
                  />
                </TableCell>

                <TableCell className="py-2">
                  <DriverCodeBadge
                    code={null}
                    surname={surname}
                    size="sm"
                    className="text-text"
                  />
                </TableCell>

                <TableCell className="hidden md:table-cell text-muted text-sm">
                  {teamId.replace(/_/g, ' ')}
                </TableCell>

                <TableCell className="hidden lg:table-cell text-right timing-mono text-muted text-sm">
                  {entry.grid_position || '—'}
                </TableCell>

                <TableCell className="text-right timing-mono text-sm font-medium">
                  {msToRaceTime(entry.predicted_race_time_ms)}
                </TableCell>

                <TableCell className="hidden sm:table-cell text-right timing-mono text-sm text-muted">
                  {formatGapMs(entry.gap_to_winner_ms)}
                </TableCell>

                <TableCell className="hidden xl:table-cell text-right timing-mono text-sm text-muted">
                  {msToLapTime(entry.predicted_avg_lap_ms)}
                </TableCell>
              </motion.tr>
            )
          })}
        </TableBody>
      </Table>
    </div>
  )
}
