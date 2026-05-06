import { createRoute } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { useState, useCallback } from 'react'
import { rootRoute } from './__root'
import { fetchDrivers } from '@/api/drivers'
import { DriverTable } from '@/components/DriverTable'
import { ErrorState } from '@/components/states/ErrorState'
import { EmptyState } from '@/components/states/EmptyState'
import { SkeletonTable } from '@/components/states/SkeletonTable'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { Pagination } from '@/components/ui/Pagination'

const PAGE_SIZE = 50

export const driversIndexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/drivers',
  component: DriversPage,
})

function DriversPage() {
  const [q, setQ] = useState('')
  const [nationality, setNationality] = useState('')
  const [offset, setOffset] = useState(0)
  const [debouncedQ, setDebouncedQ] = useState('')

  const handleSearch = useCallback((value: string) => {
    setQ(value)
    const t = setTimeout(() => {
      setDebouncedQ(value)
      setOffset(0)
    }, 300)
    return () => clearTimeout(t)
  }, [])

  const queryKey = ['drivers', { nationality: nationality || null, q: debouncedQ || null, offset, limit: PAGE_SIZE }] as const

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey,
    queryFn: () =>
      fetchDrivers({
        limit: PAGE_SIZE,
        offset,
        nationality: nationality || null,
        q: debouncedQ || null,
      }),
    staleTime: 60_000,
    placeholderData: (prev) => prev,
  })

  const totalPages = data ? Math.ceil(data.total / PAGE_SIZE) : 0
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="font-display font-bold text-3xl">Drivers</h1>
        {data && (
          <p className="text-sm text-muted">{data.total.toLocaleString()} drivers in the database</p>
        )}
      </div>

      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3">
        <Input
          placeholder="Search by name…"
          value={q}
          onChange={(e) => handleSearch(e.target.value)}
          className="sm:w-72"
        />
        <Input
          placeholder="Filter by nationality…"
          value={nationality}
          onChange={(e) => {
            setNationality(e.target.value)
            setOffset(0)
          }}
          className="sm:w-48"
        />
        {(q || nationality) && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setQ('')
              setDebouncedQ('')
              setNationality('')
              setOffset(0)
            }}
          >
            Clear
          </Button>
        )}
      </div>

      {isLoading && <SkeletonTable rows={12} cols={4} />}

      {isError && (
        <ErrorState
          message="Could not load drivers. Is the stats service running?"
          onRetry={refetch}
        />
      )}

      {data && data.items.length === 0 && (
        <EmptyState
          message="No drivers found"
          hint="Try a different search term or nationality filter."
        />
      )}

      {data && data.items.length > 0 && (
        <>
          <DriverTable drivers={data.items} />

          <Pagination
            page={currentPage}
            totalPages={totalPages}
            total={data.total}
            pageSize={PAGE_SIZE}
            onPageChange={(p) => setOffset((p - 1) * PAGE_SIZE)}
          />
        </>
      )}
    </div>
  )
}
