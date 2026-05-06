import { createRootRouteWithContext, Outlet, ScrollRestoration } from '@tanstack/react-router'
import type { QueryClient } from '@tanstack/react-query'
import { Header } from '@/components/Header'

interface RouterContext {
  queryClient: QueryClient
}

export const rootRoute = createRootRouteWithContext<RouterContext>()({
  component: RootComponent,
})

function RootComponent() {
  return (
    <div className="min-h-screen bg-bg text-text">
      <Header />
      <main className="mx-auto max-w-7xl px-4 py-8">
        <ScrollRestoration />
        <Outlet />
      </main>
    </div>
  )
}
