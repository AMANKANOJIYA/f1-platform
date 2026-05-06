import { DriverCodeBadge } from './DriverCodeBadge'
import { formatDate } from '@/lib/format'
import type { DriverDetail } from '@/api/types'

interface DriverProfileCardProps {
  driver: DriverDetail
}

export function DriverProfileCard({ driver }: DriverProfileCardProps) {
  return (
    <div className="flex flex-col gap-4">
      <DriverCodeBadge
        code={driver.code}
        surname={driver.surname}
        size="lg"
        className="text-text/20 select-none pointer-events-none absolute top-4 right-4 hidden lg:block"
      />

      <div className="flex items-start gap-4">
        {driver.permanent_number != null && (
          <div className="flex-shrink-0 w-16 h-16 rounded-lg bg-primary/10 border border-primary/20 flex items-center justify-center">
            <span className="font-display font-bold text-2xl text-primary timing-mono">
              {driver.permanent_number}
            </span>
          </div>
        )}
        <div className="flex flex-col gap-1 min-w-0">
          <DriverCodeBadge code={driver.code} surname={driver.surname} size="lg" />
          <h1 className="text-2xl font-semibold leading-tight">
            {driver.forename} <span className="font-bold">{driver.surname}</span>
          </h1>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2 text-sm">
        <div>
          <span className="text-muted text-xs uppercase tracking-wider">Nationality</span>
          <p className="font-medium mt-0.5">{driver.nationality ?? '—'}</p>
        </div>
        <div>
          <span className="text-muted text-xs uppercase tracking-wider">Date of birth</span>
          <p className="font-medium mt-0.5">{formatDate(driver.dob)}</p>
        </div>
      </div>

      {driver.url && (
        <a
          href={driver.url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-xs text-muted hover:text-primary transition-colors"
        >
          Wikipedia →
        </a>
      )}
    </div>
  )
}
