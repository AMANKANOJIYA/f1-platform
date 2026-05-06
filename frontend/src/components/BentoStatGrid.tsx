import { Card } from '@/components/ui/Card'
import { DriverProfileCard } from './DriverProfileCard'
import type { DriverDetail, DriverResultItem } from '@/api/types'

interface Stat {
  label: string
  value: number | string
  color?: string
}

function computeStats(results: DriverResultItem[]): Stat[] {
  const wins = results.filter((r) => r.position === 1).length
  const podiums = results.filter((r) => r.position != null && r.position <= 3).length
  const poles = results.filter((r) => r.grid === 1).length
  const fastestLaps = results.filter((r) => r.fastest_lap_time_ms != null).length
  const points = results.reduce((sum, r) => sum + r.points, 0)
  const seasons = new Set(results.map((r) => r.season)).size

  return [
    { label: 'Race Wins', value: wins },
    { label: 'Podiums', value: podiums },
    { label: 'Pole Positions', value: poles },
    { label: 'Fastest Laps', value: fastestLaps, color: 'text-fastest' },
    { label: 'Total Points', value: points.toFixed(0) },
    { label: 'Seasons', value: seasons },
  ]
}

interface BentoStatGridProps {
  driver: DriverDetail
  results: DriverResultItem[]
}

export function BentoStatGrid({ driver, results }: BentoStatGridProps) {
  const stats = computeStats(results)

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
      {/* Profile card — spans 2 cols × 2 rows */}
      <Card className="col-span-2 row-span-2 p-6 relative overflow-hidden">
        <DriverProfileCard driver={driver} />
      </Card>

      {/* Stat tiles */}
      {stats.map((stat) => (
        <Card key={stat.label} className="p-4 flex flex-col gap-1">
          <span className="text-xs text-muted uppercase tracking-wider">{stat.label}</span>
          <span
            className={`font-display font-bold text-2xl timing-mono ${stat.color ?? 'text-text'}`}
          >
            {stat.value}
          </span>
        </Card>
      ))}
    </div>
  )
}
