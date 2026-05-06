import { getTeamColor } from '@/lib/team-colors'

interface TeamColorStripeProps {
  teamId: string
  className?: string
}

export function TeamColorStripe({ teamId, className }: TeamColorStripeProps) {
  return (
    <div
      className={className}
      style={{
        width: '4px',
        minWidth: '4px',
        backgroundColor: getTeamColor(teamId),
        borderRadius: '2px',
      }}
      aria-hidden
    />
  )
}
