import { createRoute } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { rootRoute } from './__root'
import { fetchDriver, fetchDriverResults } from '@/api/drivers'
import { BentoStatGrid } from '@/components/BentoStatGrid'
import { ErrorState } from '@/components/states/ErrorState'
import { SkeletonBentoGrid } from '@/components/states/SkeletonCard'
import { SkeletonTable } from '@/components/states/SkeletonTable'
import { EmptyState } from '@/components/states/EmptyState'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/Table'
import { Link } from '@tanstack/react-router'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/Select'
import { Pagination } from '@/components/ui/Pagination'
import { getTeamColor } from '@/lib/team-colors'

export const driverDetailRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/drivers/$driverId',
  loader: async ({ context: { queryClient }, params: { driverId } }) => {
    await queryClient.ensureQueryData({
      queryKey: ['driver', driverId],
      queryFn: () => fetchDriver(driverId),
    })
  },
  component: DriverDetailPage,
})

function DriverDetailPage() {
  const { driverId } = driverDetailRoute.useParams()
  const [season, setSeason] = useState<string>('all')
  const [resultsPage, setResultsPage] = useState(1)
  const RESULTS_PAGE_SIZE = 25

  const { data: driver, isError: driverError, refetch: refetchDriver } = useQuery({
    queryKey: ['driver', driverId],
    queryFn: () => fetchDriver(driverId),
    staleTime: 60_000,
  })

  const { data: resultsData, isLoading: resultsLoading, isError: resultsError, refetch: refetchResults } = useQuery({
    queryKey: ['driver-results', driverId, season === 'all' ? 'all' : season],
    queryFn: () => fetchDriverResults(driverId, season === 'all' ? null : Number(season)),
    staleTime: season === 'all' ? 60_000 : 5 * 60_000,
  })

  const results = resultsData?.results ?? []

  const availableSeasons = results.length > 0
    ? [...new Set(results.map((r) => r.season))].sort((a, b) => b - a)
    : []

  const resultsTotalPages = Math.ceil(results.length / RESULTS_PAGE_SIZE)
  const pagedResults = results.slice(
    (resultsPage - 1) * RESULTS_PAGE_SIZE,
    resultsPage * RESULTS_PAGE_SIZE
  )

  if (driverError) {
    return <ErrorState message="Driver not found" onRetry={refetchDriver} />
  }

  return (
    <div className="flex flex-col gap-8">
      {/* Bento grid */}
      {!driver ? (
        <SkeletonBentoGrid />
      ) : resultsLoading ? (
        <BentoStatGrid driver={driver} results={[]} />
      ) : (
        <BentoStatGrid driver={driver} results={results} />
      )}

      {/* Career results */}
      <div className="flex flex-col gap-4">
        <div className="flex items-center justify-between flex-wrap gap-3">
          <h2 className="font-display font-semibold text-xl">Race Results</h2>
          {availableSeasons.length > 0 && (
            <Select value={season} onValueChange={(v) => { setSeason(v); setResultsPage(1) }}>
              <SelectTrigger className="w-36">
                <SelectValue placeholder="All seasons" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All seasons</SelectItem>
                {availableSeasons.map((s) => (
                  <SelectItem key={s} value={String(s)}>{s}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        </div>

        {resultsLoading && <SkeletonTable rows={8} cols={7} />}

        {resultsError && (
          <ErrorState message="Could not load results" onRetry={refetchResults} />
        )}

        {!resultsLoading && !resultsError && results.length === 0 && (
          <EmptyState
            message="No results found"
            hint={season !== 'all' ? 'Try a different season.' : undefined}
          />
        )}

        {results.length > 0 && (
          <div className="flex flex-col gap-3">
            <div className="rounded-lg border border-border overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-16">Season</TableHead>
                  <TableHead className="w-10 text-right">Rd</TableHead>
                  <TableHead>Race</TableHead>
                  <TableHead className="hidden md:table-cell">Team</TableHead>
                  <TableHead className="w-12 text-right">Grid</TableHead>
                  <TableHead className="w-12 text-right">Pos</TableHead>
                  <TableHead className="hidden sm:table-cell text-right">Pts</TableHead>
                  <TableHead className="hidden lg:table-cell text-right">Fastest Lap</TableHead>
                  <TableHead className="hidden sm:table-cell">Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {pagedResults.map((r) => {
                  const isDNF = ['R', 'D', 'E', 'W', 'F', 'N'].includes(r.position_text)
                  const teamColor = getTeamColor(r.team_id)

                  return (
                    <TableRow key={r.race_id}>
                      <TableCell className="timing-mono text-muted text-sm">{r.season}</TableCell>
                      <TableCell className="timing-mono text-muted text-sm text-right">
                        {r.round}
                      </TableCell>
                      <TableCell>
                        <Link
                          to="/races/$season/$round"
                          params={{ season: String(r.season), round: String(r.round) }}
                          className="text-sm font-medium hover:text-primary transition-colors"
                        >
                          {r.race_name}
                        </Link>
                        <p className="text-xs text-muted/60 hidden sm:block">{r.circuit_name}</p>
                      </TableCell>
                      <TableCell className="hidden md:table-cell">
                        <div className="flex items-center gap-2">
                          <div
                            className="w-1 h-4 rounded-full flex-shrink-0"
                            style={{ backgroundColor: teamColor }}
                          />
                          <span className="text-sm text-muted">{r.team_name}</span>
                        </div>
                      </TableCell>
                      <TableCell className="timing-mono text-sm text-right text-muted">
                        {r.grid || '—'}
                      </TableCell>
                      <TableCell className="timing-mono font-bold text-sm text-right">
                        {isDNF ? (
                          <span className="text-red-flag">{r.position_text}</span>
                        ) : (
                          r.position ?? '—'
                        )}
                      </TableCell>
                      <TableCell className="hidden sm:table-cell timing-mono text-sm text-right font-semibold">
                        {r.points > 0 ? r.points : <span className="text-muted">—</span>}
                      </TableCell>
                      <TableCell className="hidden lg:table-cell timing-mono text-sm text-right text-muted">
                        {r.fastest_lap_time_text ?? '—'}
                      </TableCell>
                      <TableCell className="hidden sm:table-cell text-sm">
                        <span className={isDNF ? 'text-red-flag' : 'text-muted'}>
                          {r.status_text}
                        </span>
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
            </div>
            <Pagination
              page={resultsPage}
              totalPages={resultsTotalPages}
              total={results.length}
              pageSize={RESULTS_PAGE_SIZE}
              onPageChange={setResultsPage}
            />
          </div>
        )}
      </div>
    </div>
  )
}
