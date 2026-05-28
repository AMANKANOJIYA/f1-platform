import { createRoute, Link } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { rootRoute } from './__root'
import { fetchRacePrediction } from '@/api/predictions'
import { composeRaceId, msToRaceTime } from '@/lib/format'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { PredictionTable } from '@/components/PredictionTable'
import { ErrorState } from '@/components/states/ErrorState'
import { EmptyState } from '@/components/states/EmptyState'
import { Skeleton } from '@/components/ui/Skeleton'
import { ChevronLeft, Cpu } from 'lucide-react'

export const predictRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/predict/$season/$round',
  component: PredictPage,
})

function PredictPage() {
  const { season, round } = predictRoute.useParams()
  const raceId = composeRaceId(season, round)

  const { data: prediction, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['prediction', season, round],
    queryFn: () => fetchRacePrediction(raceId),
    staleTime: 15 * 60_000,
    retry: 1,
  })

  return (
    <div className="flex flex-col gap-6">
      <Button variant="ghost" size="sm" asChild className="-ml-2 self-start">
        <Link to="/races/$season" params={{ season }}>
          <ChevronLeft className="h-4 w-4 mr-1" />
          {season} Season
        </Link>
      </Button>

      {isLoading && <PredictSkeleton />}

      {isError && (
        <ErrorState
          message={(error as any)?.message ?? `Could not predict race ${raceId}`}
          onRetry={refetch}
        />
      )}

      {prediction && (
        <>
          {/* Header */}
          <div className="relative overflow-hidden rounded-xl border border-border">
            <div
              className="absolute inset-0"
              style={{
                background:
                  'linear-gradient(135deg, var(--color-surface) 0%, var(--color-surface-2) 100%)',
              }}
            />
            <div className="glass absolute inset-0" />

            <div className="absolute right-6 top-1/2 -translate-y-1/2 select-none pointer-events-none">
              <span className="font-display font-bold text-[8rem] leading-none text-text/5 timing-mono">
                {String(round).padStart(2, '0')}
              </span>
            </div>

            <div className="relative z-10 px-6 py-8 md:px-10">
              <div className="flex flex-col gap-3">
                <div className="flex items-center gap-2">
                  <Badge variant="primary" className="font-mono text-xs">
                    <Cpu className="h-3 w-3 mr-1" />
                    PREDICTED
                  </Badge>
                  <Badge variant="muted" className="font-mono text-xs timing-mono">
                    Round {round}
                  </Badge>
                  <Badge variant="muted" className="text-xs">{season}</Badge>
                </div>

                <h1 className="font-display font-bold text-3xl md:text-4xl leading-tight">
                  Race Prediction
                </h1>

                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
                  <span className="capitalize">{prediction.circuit_id.replace(/_/g, ' ')}</span>
                  <span className="text-border">·</span>
                  <span className="timing-mono">{prediction.total_laps} laps</span>
                </div>
              </div>
            </div>
          </div>

          {/* Winner hero */}
          <div className="rounded-xl border border-primary/20 bg-primary/5 px-6 py-8 text-center">
            <p className="text-xs font-semibold uppercase tracking-widest text-primary mb-2">
              Predicted Winner
            </p>
            <p className="font-display font-bold text-4xl md:text-5xl tracking-tight">
              {prediction.winner.replace(/_/g, ' ').toUpperCase()}
            </p>
            <p className="mt-3 timing-mono text-lg text-muted">
              {msToRaceTime(prediction.finishing_order[0].predicted_race_time_ms)}
            </p>
          </div>

          {/* Finishing order */}
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="font-display font-semibold text-lg">
                Predicted Finishing Order
                <span className="ml-2 text-sm text-muted font-body font-normal">
                  {prediction.finishing_order.length} drivers
                </span>
              </h2>
            </div>
            <PredictionTable entries={prediction.finishing_order} driverMeta={prediction.driver_meta} />
          </div>

          {/* Metadata */}
          <div className="rounded-lg border border-border bg-surface p-4 text-xs text-muted flex flex-wrap gap-x-6 gap-y-2">
            <span>
              Laptime model: <span className="timing-mono">{prediction.laptime_model_version}</span>
            </span>
            <span>
              Racetime model: <span className="timing-mono">{prediction.racetime_model_version}</span>
            </span>
            <span>
              Predicted: <span className="timing-mono">{new Date(prediction.predicted_at_ms).toLocaleString()}</span>
            </span>
            <span>
              Computation: <span className="timing-mono">{prediction.computation_time_ms}ms</span>
            </span>
            <span>
              Drivers via: <span className="timing-mono">{prediction.driver_fallback}</span>
            </span>
          </div>
        </>
      )}
    </div>
  )
}

function PredictSkeleton() {
  return (
    <div className="flex flex-col gap-6">
      <Skeleton className="h-40 w-full rounded-xl" />
      <div className="rounded-xl border border-border/50 bg-surface px-6 py-12 text-center">
        <p className="font-display font-bold text-2xl text-muted animate-pulse">
          PREDICTING RACE...
        </p>
        <p className="mt-2 text-sm text-muted/60">
          Running Layer 1 + Layer 2 model composition
        </p>
      </div>
      <Skeleton className="h-64 w-full rounded-lg" />
    </div>
  )
}
