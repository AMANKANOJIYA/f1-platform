import { motion } from 'framer-motion'
import { cn } from '@/lib/cn'

interface DriverCodeBadgeProps {
  code: string | null
  surname: string
  size?: 'sm' | 'md' | 'lg'
  className?: string
}

function deriveCode(code: string | null, surname: string): string {
  if (code) return code.toUpperCase()
  return surname.slice(0, 3).toUpperCase()
}

export function DriverCodeBadge({ code, surname, size = 'md', className }: DriverCodeBadgeProps) {
  const displayCode = deriveCode(code, surname)

  return (
    <motion.span
      whileHover={{ scale: 1.05 }}
      transition={{ type: 'spring', stiffness: 400, damping: 25 }}
      className={cn(
        'driver-code inline-block select-none',
        size === 'sm' && 'text-sm',
        size === 'md' && 'text-xl',
        size === 'lg' && 'text-4xl md:text-5xl',
        className
      )}
    >
      {displayCode}
    </motion.span>
  )
}
