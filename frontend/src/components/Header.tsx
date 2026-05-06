import { Link } from '@tanstack/react-router'
import { Flag } from 'lucide-react'

export function Header() {
  return (
    <header className="sticky top-0 z-40 border-b border-border bg-bg/90 backdrop-blur-sm">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-4">
        <Link to="/" className="flex items-center gap-2 font-display font-bold text-lg tracking-tight">
          <Flag className="h-5 w-5 text-primary" />
          <span>
            F1 <span className="text-primary">Platform</span>
          </span>
        </Link>

        <nav className="flex items-center gap-1 text-sm">
          <Link
            to="/drivers"
            className="rounded px-3 py-1.5 text-muted transition-colors hover:bg-surface-2 hover:text-text [&.active]:text-text [&.active]:bg-surface-2"
          >
            Drivers
          </Link>
          <Link
            to="/races/$season"
            params={{ season: String(new Date().getFullYear()) }}
            className="rounded px-3 py-1.5 text-muted transition-colors hover:bg-surface-2 hover:text-text [&.active]:text-text [&.active]:bg-surface-2"
          >
            Races
          </Link>
        </nav>
      </div>
    </header>
  )
}
