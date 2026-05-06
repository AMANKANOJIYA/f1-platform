import axios from 'axios'
import type { ApiError } from './types'

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_STATS_API_URL ?? 'http://localhost:8001',
  timeout: 15_000,
  headers: { 'Content-Type': 'application/json' },
})

apiClient.interceptors.request.use((config) => {
  return config
})

apiClient.interceptors.response.use(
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
