import { apiClient } from './client'
import type { DriverDetail, DriversListResponse, DriverResultsResponse } from './types'

export interface DriverListParams {
  limit?: number
  offset?: number
  nationality?: string | null
  q?: string | null
}

export async function fetchDrivers(params: DriverListParams = {}): Promise<DriversListResponse> {
  const { data } = await apiClient.get<DriversListResponse>('/drivers', {
    params: {
      limit: params.limit ?? 50,
      offset: params.offset ?? 0,
      ...(params.nationality ? { nationality: params.nationality } : {}),
      ...(params.q ? { q: params.q } : {}),
    },
  })
  return data
}

export async function fetchDriver(driverId: string): Promise<DriverDetail> {
  const { data } = await apiClient.get<DriverDetail>(`/drivers/${driverId}`)
  return data
}

export async function fetchDriverResults(
  driverId: string,
  season?: number | null
): Promise<DriverResultsResponse> {
  const { data } = await apiClient.get<DriverResultsResponse>(
    `/drivers/${driverId}/results`,
    { params: season != null ? { season } : {} }
  )
  return data
}
