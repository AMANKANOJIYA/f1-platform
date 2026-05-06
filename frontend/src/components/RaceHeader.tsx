import { Badge } from '@/components/ui/Badge'
import { formatDate } from '@/lib/format'
import type { RaceDetail } from '@/api/types'

interface RaceHeaderProps {
  race: RaceDetail
}

export function RaceHeader({ race }: RaceHeaderProps) {
  return (
    <div className="relative overflow-hidden rounded-xl border border-border">
      {/* Gradient background */}
      <div
        className="absolute inset-0"
        style={{
          background:
            'linear-gradient(135deg, var(--color-surface) 0%, var(--color-surface-2) 100%)',
        }}
      />

      {/* Glassmorphism overlay */}
      <div className="glass absolute inset-0" />

      {/* Large round number — decorative */}
      <div className="absolute right-6 top-1/2 -translate-y-1/2 select-none pointer-events-none">
        <span className="font-display font-bold text-[8rem] leading-none text-text/5 timing-mono">
          {String(race.round).padStart(2, '0')}
        </span>
      </div>

      {/* Content */}
      <div className="relative z-10 px-6 py-8 md:px-10">
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2">
            <Badge variant="muted" className="font-mono text-xs timing-mono">
              Round {race.round}
            </Badge>
            <Badge variant="muted" className="text-xs">{race.season}</Badge>
          </div>

          <h1 className="font-display font-bold text-3xl md:text-4xl leading-tight">
            {race.name}
          </h1>

          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
            <span>{race.circuit_name}</span>
            {race.circuit_country && (
              <>
                <span className="text-border">·</span>
                <span>{race.circuit_country}</span>
              </>
            )}
            <span className="text-border">·</span>
            <span className="font-mono timing-mono">{formatDate(race.race_date)}</span>
          </div>
        </div>
      </div>
    </div>
  )
}
