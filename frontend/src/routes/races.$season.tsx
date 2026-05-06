import { createRoute, Link } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { rootRoute } from './__root'
import { fetchRaces } from '@/api/races'
import { RaceList } from '@/components/RaceList'
import { ErrorState } from '@/components/states/ErrorState'
import { EmptyState } from '@/components/states/EmptyState'
import { SkeletonCard } from '@/components/states/SkeletonCard'
import { Button } from '@/components/ui/Button'
import { ChevronLeft, ChevronRight } from 'lucide-react'

const CURRENT_YEAR = new Date().getFullYear()
const MIN_YEAR = 1950

export const racesSeasonRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/races/$season',
  loader: async ({ context: { queryClient }, params: { season } }) => {
    const s = Number(season)
    await queryClient.ensureQueryData({
      queryKey: ['races', s],
      queryFn: () => fetchRaces(s),
      staleTime: s < CURRENT_YEAR ? 5 * 60_000 : 60_000,
    })
  },
  component: RacesSeasonPage,
})

function RacesSeasonPage() {
  const { season: seasonParam } = racesSeasonRoute.useParams()
  const season = Number(seasonParam)

  const staleTime = season < CURRENT_YEAR ? 5 * 60_000 : 60_000

  const { data: races, isLoading, isError, refetch } = useQuery({
    queryKey: ['races', season],
    queryFn: () => fetchRaces(season),
    staleTime,
  })

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div className="flex flex-col gap-1">
          <h1 className="font-display font-bold text-3xl">{season} Season</h1>
          {races && (
            <p className="text-sm text-muted">{races.length} races</p>
          )}
        </div>

        {/* Year nav */}
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="icon"
            asChild
            disabled={season <= MIN_YEAR}
          >
            <Link to="/races/$season" params={{ season: String(season - 1) }}>
              <ChevronLeft className="h-4 w-4" />
            </Link>
          </Button>
          <span className="font-mono timing-mono text-sm w-12 text-center">{season}</span>
          <Button
            variant="outline"
            size="icon"
            asChild
            disabled={season >= CURRENT_YEAR}
          >
            <Link to="/races/$season" params={{ season: String(season + 1) }}>
              <ChevronRight className="h-4 w-4" />
            </Link>
          </Button>
        </div>
      </div>

      {isLoading && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from({ length: 9 }).map((_, i) => <SkeletonCard key={i} />)}
        </div>
      )}

      {isError && (
        <ErrorState message="Could not load races" onRetry={refetch} />
      )}

      {races && races.length === 0 && (
        <EmptyState
          message={`No races found for ${season}`}
          hint="Try a different season."
        />
      )}

      {races && races.length > 0 && (
        <RaceList races={races} season={season} />
      )}
    </div>
  )
}
