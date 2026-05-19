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

// ---------- Replay ----------

export interface ReplayTrack {
  centerline: [number, number][]
  bounding_box: {
    min_x: number
    max_x: number
    min_y: number
    max_y: number
  }
}

export interface ReplayStartFinish {
  x_dm: number
  y_dm: number
  heading_dx: number
  heading_dy: number
}

export interface ReplayLap {
  lap_number: number
  lap_time_ms: number | null
  compound: string | null
  tire_life: number | null
  sector1_ms: number | null
  sector2_ms: number | null
  sector3_ms: number | null
  is_personal_best: boolean
  gap_to_leader_at_end_ms: number | null
}

export interface ReplayDriverRaw {
  driver_id: string
  code: string
  forename: string
  surname: string
  team_id: string
  team_color: null
  grid_position: number | null
  final_position: number | null
  final_status: string
  final_points: number
  fastest_lap_rank: number | null
  laps: ReplayLap[]
  samples: {
    x: number[]
    y: number[]
    status: number[]
  }
}

export interface ReplayDataResponse {
  race_id: string
  race_name: string
  circuit_id: string
  duration_ms: number
  sample_interval_ms: number
  start_finish: ReplayStartFinish | null
  track: ReplayTrack
  drivers: ReplayDriverRaw[]
}

// Typed-array version used inside the app after useReplayData processes raw response
export interface ReplayDriver {
  driver_id: string
  code: string
  forename: string
  surname: string
  team_id: string
  team_color: string
  grid_position: number | null
  final_position: number | null
  final_status: string
  final_points: number
  fastest_lap_rank: number | null
  laps: ReplayLap[]
  x: Int32Array
  y: Int32Array
  status: Uint8Array
}

export interface ReplayManifest {
  race_id: string
  race_name: string
  circuit_id: string
  duration_ms: number
  sample_interval_ms: number
  start_finish: ReplayStartFinish | null
  track: ReplayTrack
}
