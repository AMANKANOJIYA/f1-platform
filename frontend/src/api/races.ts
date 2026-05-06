import { apiClient } from './client'
import type { RaceDetail, RaceSummary } from './types'

export async function fetchRaces(season: number): Promise<RaceSummary[]> {
  const { data } = await apiClient.get<RaceSummary[]>(`/races/${season}`)
  return data
}

export async function fetchRaceResults(raceId: string): Promise<RaceDetail> {
  const { data } = await apiClient.get<RaceDetail>(`/races/${raceId}/results`)
  return data
}
