import { apiClient } from './client'
import type { RaceDetail, RaceSummary, ReplayDataResponse } from './types'

export async function fetchRaces(season: number): Promise<RaceSummary[]> {
  const { data } = await apiClient.get<RaceSummary[]>(`/races/${season}`)
  return data
}

export async function fetchRaceResults(raceId: string): Promise<RaceDetail> {
  const { data } = await apiClient.get<RaceDetail>(`/races/${raceId}/results`)
  return data
}

export async function fetchReplayData(raceId: string): Promise<ReplayDataResponse> {
  const { data } = await apiClient.get<ReplayDataResponse>(`/races/${raceId}/replay-data`)
  return data
}
