import { useState } from 'react'
import { Link } from '@tanstack/react-router'
import { motion } from 'framer-motion'
import { getTeamColor } from '@/lib/team-colors'
import { DriverCodeBadge } from './DriverCodeBadge'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/Table'
import { Pagination } from '@/components/ui/Pagination'
import type { RaceResultItem } from '@/api/types'

const STAGGER_MS = 50
const STAGGER_CAP_MS = 800
const PAGE_SIZE = 20

interface RaceResultsTableProps {
  results: RaceResultItem[]
}

function isDNF(positionText: string): boolean {
  return ['R', 'D', 'E', 'W', 'F', 'N'].includes(positionText)
}

export function RaceResultsTable({ results }: RaceResultsTableProps) {
  const [page, setPage] = useState(1)
  const totalPages = Math.ceil(results.length / PAGE_SIZE)
  const pagedResults = results.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  const fastestLapResult = results.reduce<RaceResultItem | null>((best, r) => {
    if (!r.fastest_lap_time_text) return best
    if (!best || !best.fastest_lap_time_text) return r
    return r.fastest_lap_time_text < best.fastest_lap_time_text ? r : best
  }, null)

  return (
    <div className="flex flex-col gap-3">
    <div className="rounded-lg border border-border overflow-hidden">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-10 text-right">Pos</TableHead>
            <TableHead className="w-2 p-0" />
            <TableHead className="w-20">Driver</TableHead>
            <TableHead>Name</TableHead>
            <TableHead className="hidden md:table-cell">Team</TableHead>
            <TableHead className="hidden lg:table-cell w-12 text-right">Grid</TableHead>
            <TableHead className="hidden lg:table-cell w-12 text-right">Laps</TableHead>
            <TableHead className="hidden sm:table-cell text-right">Gap / Status</TableHead>
            <TableHead className="hidden xl:table-cell text-right">Fastest Lap</TableHead>
            <TableHead className="w-12 text-right">Pts</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {pagedResults.map((result, index) => {
            const delayMs = Math.min(index * STAGGER_MS, STAGGER_CAP_MS)
            const teamColor = getTeamColor(result.team_id)
            const isFastestLap = fastestLapResult?.driver_id === result.driver_id
            const dnf = isDNF(result.position_text)

            return (
              <motion.tr
                key={result.driver_id}
                initial={{ opacity: 0, x: -4 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.25, delay: delayMs / 1000, ease: 'easeOut' }}
                className={[
                  'border-b border-border transition-colors hover:bg-surface-2/50',
                  isFastestLap ? 'border-l border-l-fastest/60' : '',
                ].join(' ')}
              >
                {/* Position */}
                <TableCell className="text-right timing-mono font-bold text-sm w-10 pr-2">
                  {result.position ?? result.position_order}
                </TableCell>

                {/* Team color stripe */}
                <TableCell className="w-2 p-0 py-0">
                  <div
                    style={{ width: '4px', backgroundColor: teamColor }}
                    className="h-full min-h-[36px] rounded-sm"
                  />
                </TableCell>

                {/* Driver code */}
                <TableCell className="py-2">
                  <Link to="/drivers/$driverId" params={{ driverId: result.driver_id }}>
                    <DriverCodeBadge
                      code={null}
                      surname={result.surname}
                      size="sm"
                      className="text-text"
                    />
                  </Link>
                </TableCell>

                {/* Full name */}
                <TableCell>
                  <Link
                    to="/drivers/$driverId"
                    params={{ driverId: result.driver_id }}
                    className="hover:text-primary transition-colors"
                  >
                    <span className="text-sm font-medium">
                      {result.forename} {result.surname}
                    </span>
                  </Link>
                </TableCell>

                {/* Team */}
                <TableCell className="hidden md:table-cell text-muted text-sm">
                  {result.team_name}
                </TableCell>

                {/* Grid */}
                <TableCell className="hidden lg:table-cell text-right timing-mono text-muted text-sm">
                  {result.grid || '—'}
                </TableCell>

                {/* Laps */}
                <TableCell className="hidden lg:table-cell text-right timing-mono text-muted text-sm">
                  {result.laps_completed}
                </TableCell>

                {/* Gap / Status */}
                <TableCell className="hidden sm:table-cell text-right timing-mono text-sm">
                  <span className={dnf ? 'text-red-flag' : 'text-muted'}>
                    {dnf ? result.status_text : (result.status_text || '—')}
                  </span>
                </TableCell>

                {/* Fastest lap */}
                <TableCell className="hidden xl:table-cell text-right timing-mono text-sm">
                  {result.fastest_lap_time_text ? (
                    <span className={isFastestLap ? 'text-fastest' : 'text-muted'}>
                      {result.fastest_lap_time_text}
                    </span>
                  ) : (
                    <span className="text-muted/40">—</span>
                  )}
                </TableCell>

                {/* Points */}
                <TableCell className="text-right timing-mono font-semibold text-sm">
                  {result.points > 0 ? result.points : (
                    <span className="text-muted">—</span>
                  )}
                </TableCell>
              </motion.tr>
            )
          })}
        </TableBody>
      </Table>
    </div>
    <Pagination
      page={page}
      totalPages={totalPages}
      total={results.length}
      pageSize={PAGE_SIZE}
      onPageChange={setPage}
    />
    </div>
  )
}
