import { createRoute, Link } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { rootRoute } from './__root'
import { fetchRaces } from '@/api/races'
import { RaceList } from '@/components/RaceList'
import { ErrorState } from '@/components/states/ErrorState'
import { EmptyState } from '@/components/states/EmptyState'
import { SkeletonCard } from '@/components/states/SkeletonCard'
import { Button } from '@/components/ui/Button'

const CURRENT_YEAR = new Date().getFullYear()

export const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: IndexPage,
})

function IndexPage() {
  const { data: races, isLoading, isError, refetch } = useQuery({
    queryKey: ['races', CURRENT_YEAR],
    queryFn: () => fetchRaces(CURRENT_YEAR),
    staleTime: 60_000,
  })

  return (
    <div className="flex flex-col gap-12">
      {/* Hero */}
      <section className="flex flex-col gap-4 pt-8 pb-4">
        <div className="flex items-center gap-3">
          <div className="h-1 w-12 bg-primary rounded-full" />
          <span className="text-muted text-sm uppercase tracking-widest font-medium">
            F1 Platform
          </span>
        </div>
        <h1 className="font-display font-bold text-5xl md:text-6xl leading-tight">
          Formula 1<br />
          <span className="text-primary">Stats &amp; History</span>
        </h1>
        <p className="text-muted max-w-lg text-lg">
          Complete race results, driver profiles, and timing data from every season.
        </p>
        <div className="flex items-center gap-3 mt-2">
          <Button asChild>
            <Link to="/drivers">Browse Drivers</Link>
          </Button>
          <Button variant="outline" asChild>
            <Link to="/races/$season" params={{ season: String(CURRENT_YEAR) }}>
              {CURRENT_YEAR} Season
            </Link>
          </Button>
        </div>
      </section>

      {/* Current season races */}
      <section className="flex flex-col gap-4">
        <div className="flex items-center justify-between">
          <h2 className="font-display font-semibold text-xl">
            {CURRENT_YEAR} Season
          </h2>
          <Link
            to="/races/$season"
            params={{ season: String(CURRENT_YEAR) }}
            className="text-sm text-muted hover:text-primary transition-colors"
          >
            View all →
          </Link>
        </div>

        {isLoading && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {Array.from({ length: 6 }).map((_, i) => <SkeletonCard key={i} />)}
          </div>
        )}

        {isError && (
          <ErrorState
            message="Could not load races. Is the stats service running?"
            onRetry={refetch}
          />
        )}

        {races && races.length === 0 && (
          <EmptyState
            message={`No races found for ${CURRENT_YEAR}`}
            hint="The season schedule may not be loaded yet."
          />
        )}

        {races && races.length > 0 && (
          <RaceList races={races.slice(0, 6)} season={CURRENT_YEAR} />
        )}
      </section>
    </div>
  )
}
