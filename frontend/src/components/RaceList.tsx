import { Link } from '@tanstack/react-router'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Badge } from '@/components/ui/Badge'
import { formatDate } from '@/lib/format'
import type { RaceSummary } from '@/api/types'

interface RaceListProps {
  races: RaceSummary[]
  season: number
}

export function RaceList({ races, season }: RaceListProps) {
  const today = new Date()

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
      {races.map((race) => {
        const raceDate = race.race_date ? new Date(race.race_date) : null
        const isPast = raceDate ? raceDate < today : false

        return (
          <Link
            key={race.race_id}
            to="/races/$season/$round"
            params={{ season: String(season), round: String(race.round) }}
            className="group"
          >
            <Card className="h-full transition-colors group-hover:border-primary/40 group-hover:bg-surface/80">
              <CardHeader className="pb-2">
                <div className="flex items-start justify-between gap-2">
                  <span className="font-mono text-xs text-muted timing-mono">
                    R{String(race.round).padStart(2, '0')}
                  </span>
                  {isPast && (
                    <Badge variant="muted" className="text-xs">Results</Badge>
                  )}
                </div>
                <CardTitle className="text-base leading-snug group-hover:text-primary transition-colors">
                  {race.name}
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-sm text-muted">{race.circuit_name}</p>
                {race.circuit_country && (
                  <p className="text-xs text-muted/60 mt-0.5">{race.circuit_country}</p>
                )}
                <p className="text-xs text-muted mt-2 font-mono timing-mono">
                  {formatDate(race.race_date)}
                </p>
              </CardContent>
            </Card>
          </Link>
        )
      })}
    </div>
  )
}
