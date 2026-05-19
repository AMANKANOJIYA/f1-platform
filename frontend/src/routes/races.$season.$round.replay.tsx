import { createRoute, Link } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { useState, useRef, useCallback } from 'react'
import { ChevronLeft } from 'lucide-react'
import { AnimatePresence } from 'framer-motion'
import { rootRoute } from './__root'
import { fetchReplayData, fetchRaceResults } from '@/api/races'
import { composeRaceId } from '@/lib/format'
import { useReplayData } from '@/hooks/useReplayData'
import { useReplayClock } from '@/hooks/useReplayClock'
import { useReplayDerivedState } from '@/hooks/useReplayDerivedState'
import { ReplayCanvas } from '@/components/replay/ReplayCanvas'
import { ReplayControls } from '@/components/replay/ReplayControls'
import { ReplayLeaderboard } from '@/components/replay/ReplayLeaderboard'
import { DriverDetailPanel } from '@/components/replay/DriverDetailPanel'
import { LapCounterOverlay } from '@/components/replay/LapCounterOverlay'
import { CarTooltip } from '@/components/replay/CarTooltip'
import { RaceHeader } from '@/components/RaceHeader'
import { ErrorState } from '@/components/states/ErrorState'
import { EmptyState } from '@/components/states/EmptyState'
import { Skeleton } from '@/components/ui/Skeleton'
import { Button } from '@/components/ui/Button'
import type { ApiError } from '@/api/types'

const CURRENT_YEAR = new Date().getFullYear()

export const raceReplayRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/races/$season/$round/replay',
  loader: async ({ context: { queryClient }, params: { season, round } }) => {
    const raceId = composeRaceId(season, round)
    const s = Number(season)
    await Promise.all([
      queryClient.ensureQueryData({
        queryKey: ['race-results', season, round],
        queryFn: () => fetchRaceResults(raceId),
        staleTime: s < CURRENT_YEAR ? 5 * 60_000 : 60_000,
      }),
      queryClient.ensureQueryData({
        queryKey: ['replay', raceId],
        queryFn: () => fetchReplayData(raceId),
        staleTime: 5 * 60_000,
      }),
    ])
  },
  component: RaceReplayPage,
})

function SkeletonReplay() {
  return (
    <div className="flex flex-col gap-4 flex-1 min-h-0">
      <Skeleton className="h-40 w-full rounded-xl" />
      <div className="flex flex-1 gap-0 min-h-0">
        <Skeleton className="flex-1 rounded-l-xl" style={{ minHeight: 400 }} />
        <div className="flex flex-col gap-2 p-3" style={{ width: 280 }}>
          {Array.from({ length: 20 }).map((_, i) => (
            <Skeleton key={i} className="h-8 w-full rounded" />
          ))}
        </div>
      </div>
      <Skeleton className="h-14 w-full rounded-xl" />
    </div>
  )
}

function RaceReplayPage() {
  const { season, round } = raceReplayRoute.useParams()
  const raceId = composeRaceId(season, round)
  const s = Number(season)

  const raceQuery = useQuery({
    queryKey: ['race-results', season, round],
    queryFn: () => fetchRaceResults(raceId),
    staleTime: s < CURRENT_YEAR ? 5 * 60_000 : 60_000,
  })

  const { data: replayData, isLoading: replayLoading, isError: replayError, error: replayRawError, refetch: replayRefetch } = useReplayData(raceId)

  const isLoading = raceQuery.isLoading || replayLoading
  const isRaceError = raceQuery.isError
  const apiError = replayRawError as ApiError | null
  const isReplayNotFound = replayError && apiError?.status === 404

  const clock = useReplayClock(
    replayData?.manifest.duration_ms ?? 0,
    replayData?.manifest.sample_interval_ms ?? 250,
    replayData?.drivers.length ?? 0,
  )

  const derived = useReplayDerivedState(
    replayData?.drivers ?? [],
    clock.cursors,
    clock.currentTimeMs,
  )

  // Selected driver panel
  const [selectedDriverIdx, setSelectedDriverIdx] = useState<number | null>(null)

  // Hover tooltip state: driver index + last known mouse position
  const [hoveredDriverIdx, setHoveredDriverIdx] = useState<number | null>(null)
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 })

  const handleCarHover = useCallback((idx: number | null) => {
    setHoveredDriverIdx(idx)
  }, [])

  // Track mouse position for tooltip placement
  const handleMouseMove = useCallback((e: React.MouseEvent) => {
    setMousePos({ x: e.clientX, y: e.clientY })
  }, [])

  const handleCarClick = useCallback((idx: number) => {
    setSelectedDriverIdx((prev) => prev === idx ? null : idx)
  }, [])

  const handleDriverClick = useCallback((idx: number) => {
    setSelectedDriverIdx((prev) => prev === idx ? null : idx)
  }, [])

  // Fullscreen: target the page-level container (header + canvas + controls all visible)
  const fullscreenContainerRef = useRef<HTMLDivElement>(null)

  return (
    <div
      ref={fullscreenContainerRef}
      className="flex flex-col gap-4 h-[calc(100vh-7rem)]"
      onMouseMove={handleMouseMove}
    >
      <Button variant="ghost" size="sm" asChild className="-ml-2 self-start">
        <Link to="/races/$season/$round" params={{ season, round }}>
          <ChevronLeft className="h-4 w-4 mr-1" />
          Race Results
        </Link>
      </Button>

      {isLoading && <SkeletonReplay />}

      {!isLoading && (isRaceError || (!replayData && !isReplayNotFound && replayError)) && (
        <ErrorState
          message={`Could not load replay for ${raceId}`}
          onRetry={() => { void raceQuery.refetch(); void replayRefetch() }}
        />
      )}

      {!isLoading && isReplayNotFound && (
        <EmptyState
          message="Replay data not available for this race."
          hint="Position data is ingested from 2018 onwards; older races coming soon."
        />
      )}

      {!isLoading && raceQuery.data && replayData && (
        <>
          <RaceHeader race={raceQuery.data} />

          {!replayData.manifest.start_finish && (
            <div className="rounded-lg border border-yellow-600/40 bg-yellow-900/20 px-4 py-2 text-sm text-yellow-200">
              ⚠ Limited telemetry — grid positions and start/finish unavailable for this race
            </div>
          )}

          {/* Canvas + Leaderboard + optional detail panel */}
          <div className="flex flex-1 min-h-0 rounded-xl overflow-hidden border border-border">
            {/* Canvas */}
            <div className="flex-1 min-w-0 relative">
              <ReplayCanvas
                track={replayData.manifest.track}
                startFinish={replayData.manifest.start_finish}
                drivers={replayData.drivers}
                cursors={clock.cursors}
                currentTimeMs={clock.currentTimeMs}
                onCarClick={handleCarClick}
                onCarHover={handleCarHover}
              />
              <LapCounterOverlay
                drivers={replayData.drivers}
                derived={derived}
              />
            </div>

            {/* Leaderboard — always visible */}
            <ReplayLeaderboard
              drivers={replayData.drivers}
              cursors={clock.cursors}
              derived={derived}
              onDriverClick={handleDriverClick}
            />

            {/* Driver detail panel — slides in alongside leaderboard */}
            <AnimatePresence>
              {selectedDriverIdx !== null && (
                <DriverDetailPanel
                  driver={replayData.drivers[selectedDriverIdx]}
                  derived={derived.perDriver[selectedDriverIdx]}
                  onClose={() => setSelectedDriverIdx(null)}
                />
              )}
            </AnimatePresence>
          </div>

          {/* Controls */}
          <div className="rounded-xl overflow-hidden border border-border flex-shrink-0">
            <ReplayControls
              isPlaying={clock.isPlaying}
              currentTimeMs={clock.currentTimeMs}
              durationMs={replayData.manifest.duration_ms}
              speed={clock.speed}
              fullscreenTarget={fullscreenContainerRef}
              onPlay={clock.play}
              onPause={clock.pause}
              onSeek={clock.seek}
              onSetSpeed={clock.setSpeed}
            />
          </div>

          {/* Car hover tooltip — rendered in page space, not inside canvas */}
          {hoveredDriverIdx !== null && replayData.drivers[hoveredDriverIdx] && derived.perDriver[hoveredDriverIdx] && (
            <CarTooltip
              driver={replayData.drivers[hoveredDriverIdx]}
              derived={derived.perDriver[hoveredDriverIdx]}
              mouseX={mousePos.x}
              mouseY={mousePos.y}
            />
          )}
        </>
      )}
    </div>
  )
}
