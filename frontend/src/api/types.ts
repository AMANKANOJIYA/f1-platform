// Mirrors Pydantic models in services/stats/app/models/

export interface DriverSummary {
  driver_id: string
  forename: string
  surname: string
  nationality: string | null
  code: string | null
  permanent_number: number | null
  url: string | null
}

export interface DriverDetail extends DriverSummary {
  dob: string | null  // ISO date string
}

export interface DriversListResponse {
  items: DriverSummary[]
  limit: number
  offset: number
  total: number
}

export interface DriverResultItem {
  race_id: string
  season: number
  round: number
  race_name: string
  race_date: string | null
  circuit_id: string
  circuit_name: string
  team_id: string
  team_name: string
  grid: number
  position: number | null
  position_text: string
  laps_completed: number
  points: number
  status_text: string
  fastest_lap_time_text: string | null
  fastest_lap_time_ms: number | null
}

export interface DriverResultsResponse {
  driver_id: string
  results: DriverResultItem[]
}

export interface RaceSummary {
  race_id: string
  season: number
  round: number
  name: string
  race_date: string | null
  circuit_id: string
  circuit_name: string
  circuit_country: string | null
}

export interface RaceResultItem {
  driver_id: string
  forename: string
  surname: string
  team_id: string
  team_name: string
  grid: number
  position: number | null
  position_text: string
  position_order: number
  laps_completed: number
  points: number
  status_text: string
  fastest_lap_time_text: string | null
}

export interface RaceDetail extends RaceSummary {
  results: RaceResultItem[]
}

export interface ApiError {
  message: string
  status: number
}
