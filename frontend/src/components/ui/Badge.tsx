import * as React from 'react'
import { cva, type VariantProps } from 'class-variance-authority'
import { cn } from '@/lib/cn'

const badgeVariants = cva(
  'inline-flex items-center rounded border px-2 py-0.5 text-xs font-semibold transition-colors',
  {
    variants: {
      variant: {
        default: 'border-border bg-surface-2 text-text',
        primary: 'border-primary/30 bg-primary/10 text-primary',
        fastest: 'border-fastest/30 bg-fastest/10 text-fastest',
        dnf: 'border-red-flag/30 bg-red-flag/10 text-red-flag',
        muted: 'border-transparent bg-surface-2 text-muted',
      },
    },
    defaultVariants: { variant: 'default' },
  }
)

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <div className={cn(badgeVariants({ variant }), className)} {...props} />
}
