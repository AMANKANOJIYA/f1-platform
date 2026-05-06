import { Flag } from 'lucide-react'

interface EmptyStateProps {
  message: string
  hint?: string
}

export function EmptyState({ message, hint }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-16 text-center">
      <Flag className="h-10 w-10 text-muted opacity-40" />
      <p className="text-sm font-medium text-muted">{message}</p>
      {hint && <p className="text-xs text-muted/60">{hint}</p>}
    </div>
  )
}
