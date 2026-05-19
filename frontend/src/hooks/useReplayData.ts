import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { fetchReplayData } from '@/api/races'
import { getTeamColor } from '@/lib/team-colors'
import type { ReplayDriver, ReplayManifest } from '@/api/types'

const STALE_TIME = 5 * 60_000

export interface ReplayData {
  manifest: ReplayManifest
  drivers: ReplayDriver[]
}

export function useReplayData(raceId: string) {
  const query = useQuery({
    queryKey: ['replay', raceId],
    queryFn: () => fetchReplayData(raceId),
    staleTime: STALE_TIME,
  })

  const processed = useMemo<ReplayData | undefined>(() => {
    const raw = query.data
    if (!raw) return undefined

    const manifest: ReplayManifest = {
      race_id: raw.race_id,
      race_name: raw.race_name,
      circuit_id: raw.circuit_id,
      duration_ms: raw.duration_ms,
      sample_interval_ms: raw.sample_interval_ms,
      start_finish: raw.start_finish,
      track: raw.track,
    }

    const drivers: ReplayDriver[] = raw.drivers.map((d) => ({
      driver_id: d.driver_id,
      code: d.code,
      forename: d.forename,
      surname: d.surname,
      team_id: d.team_id,
      team_color: getTeamColor(d.team_id),
      grid_position: d.grid_position,
      final_position: d.final_position,
      final_status: d.final_status,
      final_points: d.final_points,
      fastest_lap_rank: d.fastest_lap_rank,
      laps: d.laps,
      x: Int32Array.from(d.samples.x),
      y: Int32Array.from(d.samples.y),
      status: Uint8Array.from(d.samples.status),
    }))

    return { manifest, drivers }
  }, [query.data])

  return {
    data: processed,
    isLoading: query.isLoading,
    isError: query.isError,
    error: query.error,
    refetch: query.refetch,
  }
}
