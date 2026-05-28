import { createRoute, Link } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { rootRoute } from './__root'
import { fetchRaceResults } from '@/api/races'
import { composeRaceId } from '@/lib/format'
import { RaceHeader } from '@/components/RaceHeader'
import { RaceResultsTable } from '@/components/RaceResultsTable'
import { ErrorState } from '@/components/states/ErrorState'
import { EmptyState } from '@/components/states/EmptyState'
import { SkeletonTable } from '@/components/states/SkeletonTable'
import { Skeleton } from '@/components/ui/Skeleton'
import { ChevronLeft, Clapperboard, Cpu } from 'lucide-react'
import { Button } from '@/components/ui/Button'

const CURRENT_YEAR = new Date().getFullYear()

export const raceDetailRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/races/$season/$round',
  loader: async ({ context: { queryClient }, params: { season, round } }) => {
    const raceId = composeRaceId(season, round)
    const s = Number(season)
    await queryClient.ensureQueryData({
      queryKey: ['race-results', season, round],
      queryFn: () => fetchRaceResults(raceId),
      staleTime: s < CURRENT_YEAR ? 5 * 60_000 : 60_000,
    })
  },
  component: RaceDetailPage,
})

function RaceDetailPage() {
  const { season, round } = raceDetailRoute.useParams()
  const raceId = composeRaceId(season, round)
  const s = Number(season)

  const { data: race, isLoading, isError, refetch } = useQuery({
    queryKey: ['race-results', season, round],
    queryFn: () => fetchRaceResults(raceId),
    staleTime: s < CURRENT_YEAR ? 5 * 60_000 : 60_000,
  })

  return (
    <div className="flex flex-col gap-6">
      <Button variant="ghost" size="sm" asChild className="-ml-2 self-start">
        <Link to="/races/$season" params={{ season }}>
          <ChevronLeft className="h-4 w-4 mr-1" />
          {season} Season
        </Link>
      </Button>

      {isLoading && (
        <>
          <Skeleton className="h-40 w-full rounded-xl" />
          <SkeletonTable rows={20} cols={8} />
        </>
      )}

      {isError && (
        <ErrorState
          message={`Race ${raceId} not found`}
          onRetry={refetch}
        />
      )}

      {race && (
        <>
          <RaceHeader race={race} />

          {race.results.length === 0 ? (
            <div className="flex flex-col gap-4">
              <EmptyState
                message="No results available yet"
                hint="Results are published after the race is complete."
              />
              <div className="flex justify-center">
                <Button variant="outline" size="sm" asChild>
                  <Link to="/predict/$season/$round" params={{ season, round }}>
                    <Cpu className="h-4 w-4 mr-1.5" />
                    Predict this race
                  </Link>
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              <div className="flex items-center justify-between">
                <h2 className="font-display font-semibold text-lg">
                  Race Results
                  <span className="ml-2 text-sm text-muted font-body font-normal">
                    {race.results.length} classified
                  </span>
                </h2>
                <div className="flex items-center gap-2">
                  <Button variant="outline" size="sm" asChild>
                    <Link to="/predict/$season/$round" params={{ season, round }}>
                      <Cpu className="h-4 w-4 mr-1.5" />
                      {race.results.length > 0 ? 'Compare with prediction' : 'Predict this race'}
                    </Link>
                  </Button>
                  <Button variant="outline" size="sm" asChild>
                    <Link to="/races/$season/$round/replay" params={{ season, round }}>
                      <Clapperboard className="h-4 w-4 mr-1.5" />
                      Watch Replay
                    </Link>
                  </Button>
                </div>
              </div>
              <RaceResultsTable results={race.results} />
            </div>
          )}
        </>
      )}
    </div>
  )
}
