import axios from 'axios'
import type { ApiError } from './types'

export const predictClient = axios.create({
  baseURL: import.meta.env.VITE_PREDICT_API_URL ?? 'http://localhost:8003',
  timeout: 30_000,
  headers: { 'Content-Type': 'application/json' },
})

predictClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const apiError: ApiError = {
      message:
        error.response?.data?.detail ??
        error.message ??
        'An unexpected error occurred',
      status: error.response?.status ?? 0,
    }
    return Promise.reject(apiError)
  }
)

export interface PredictionStint {
  compound: string
  start_lap: number
  end_lap: number
}

export interface PredictionEntry {
  position: number
  driver_id: string
  grid_position: number
  predicted_race_time_ms: number
  gap_to_winner_ms: number
  predicted_avg_lap_ms: number
  stint_plan: PredictionStint[]
}

export interface RacePrediction {
  race_id: string
  circuit_id: string
  season: number
  total_laps: number
  predicted_at_ms: number
  laptime_model_version: string
  racetime_model_version: string
  driver_fallback: string
  driver_meta?: Record<string, { surname: string; team_id: string }>
  winner: string
  podium: string[]
  finishing_order: PredictionEntry[]
  computation_time_ms: number
}

export async function fetchRacePrediction(raceId: string): Promise<RacePrediction> {
  const { data } = await predictClient.get<RacePrediction>(`/predict/race/${raceId}/full`)
  return data
}
