import React from 'react'
import ReactDOM from 'react-dom/client'
import { RouterProvider, createRouter } from '@tanstack/react-router'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import { rootRoute } from './routes/__root'
import { indexRoute } from './routes/index'
import { driversIndexRoute } from './routes/drivers.index'
import { driverDetailRoute } from './routes/drivers.$driverId'
import { racesSeasonRoute } from './routes/races.$season'
import { raceDetailRoute } from './routes/races.$season.$round'
import { raceReplayRoute } from './routes/races.$season.$round.replay'
import { predictRoute } from './routes/predict.$season.$round'

import { ThemeProvider } from './components/ThemeProvider'
import '@/styles/globals.css'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
})

const routeTree = rootRoute.addChildren([
  indexRoute,
  driversIndexRoute,
  driverDetailRoute,
  racesSeasonRoute,
  raceDetailRoute,
  raceReplayRoute,
  predictRoute,
])

const router = createRouter({
  routeTree,
  context: { queryClient },
  defaultPreload: 'intent',
})

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router
  }
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <RouterProvider router={router} />
      </ThemeProvider>
    </QueryClientProvider>
  </React.StrictMode>
)
