import { useEffect, useRef, useState } from 'react'
import { Pause, Play, Maximize2, Minimize2 } from 'lucide-react'
import { msToRaceTime } from '@/lib/format'
import type { PlaybackSpeed } from '@/hooks/useReplayClock'

interface ReplayControlsProps {
  isPlaying: boolean
  currentTimeMs: number
  durationMs: number
  speed: PlaybackSpeed
  fullscreenTarget: React.RefObject<HTMLElement | null>
  onPlay: () => void
  onPause: () => void
  onSeek: (timeMs: number) => void
  onSetSpeed: (speed: PlaybackSpeed) => void
}

const SPEED_OPTIONS: PlaybackSpeed[] = [0.5, 1, 2, 4]

function enterFullscreen(el: HTMLElement): void {
  try {
    if (el.requestFullscreen) {
      void el.requestFullscreen()
    } else {
      // Safari / older browsers
      const s = el as HTMLElement & {
        webkitRequestFullscreen?: () => Promise<void>
        mozRequestFullScreen?: () => Promise<void>
      }
      void (s.webkitRequestFullscreen?.() ?? s.mozRequestFullScreen?.())
    }
  } catch {
    // Fullscreen not available in this context — ignore silently
  }
}

function exitFullscreen(): void {
  try {
    if (document.exitFullscreen) {
      void document.exitFullscreen()
    } else {
      const d = document as Document & {
        webkitExitFullscreen?: () => Promise<void>
        mozCancelFullScreen?: () => Promise<void>
      }
      void (d.webkitExitFullscreen?.() ?? d.mozCancelFullScreen?.())
    }
  } catch {
    // ignore
  }
}

function isFullscreenActive(): boolean {
  const d = document as Document & {
    webkitFullscreenElement?: Element | null
    mozFullScreenElement?: Element | null
  }
  return !!(document.fullscreenElement ?? d.webkitFullscreenElement ?? d.mozFullScreenElement)
}

export function ReplayControls({
  isPlaying,
  currentTimeMs,
  durationMs,
  speed,
  fullscreenTarget,
  onPlay,
  onPause,
  onSeek,
  onSetSpeed,
}: ReplayControlsProps) {
  const [isFullscreen, setIsFullscreen] = useState(false)
  const wasFullscreenRef = useRef(false)

  useEffect(() => {
    const handler = () => {
      const active = isFullscreenActive()
      setIsFullscreen(active)
      // Set body attribute for CSS hiding of site Header (clarification #5)
      document.body.setAttribute('data-fullscreen', active ? 'true' : 'false')
      wasFullscreenRef.current = active
    }
    document.addEventListener('fullscreenchange', handler)
    document.addEventListener('webkitfullscreenchange', handler)
    document.addEventListener('mozfullscreenchange', handler)
    return () => {
      document.removeEventListener('fullscreenchange', handler)
      document.removeEventListener('webkitfullscreenchange', handler)
      document.removeEventListener('mozfullscreenchange', handler)
    }
  }, [])

  const toggleFullscreen = () => {
    if (isFullscreen) {
      exitFullscreen()
    } else if (fullscreenTarget.current) {
      enterFullscreen(fullscreenTarget.current)
    }
  }

  return (
    <div
      className="flex items-center gap-4 px-4 py-3 border-t border-border"
      style={{ background: 'var(--color-surface)' }}
    >
      {/* Play / Pause */}
      <button
        onClick={isPlaying ? onPause : onPlay}
        className="flex-shrink-0 flex items-center justify-center w-9 h-9 rounded-full border border-border hover:bg-surface-2 transition-colors"
        aria-label={isPlaying ? 'Pause' : 'Play'}
      >
        {isPlaying
          ? <Pause className="w-4 h-4 text-text" />
          : <Play  className="w-4 h-4 text-text" />
        }
      </button>

      {/* Current time */}
      <span className="flex-shrink-0 text-xs font-mono timing-mono text-muted w-20 text-right">
        {msToRaceTime(Math.floor(currentTimeMs))}
      </span>

      {/* Scrubber */}
      <input
        type="range"
        min={0}
        max={durationMs}
        step={250}
        value={Math.floor(currentTimeMs)}
        onChange={(e) => onSeek(Number(e.target.value))}
        className="flex-1 h-1 appearance-none rounded-full cursor-pointer"
        style={{ accentColor: 'var(--color-primary)' }}
        aria-label="Scrubber"
      />

      {/* Total time */}
      <span className="flex-shrink-0 text-xs font-mono timing-mono text-muted w-20">
        {msToRaceTime(durationMs)}
      </span>

      {/* Speed pills */}
      <div className="flex-shrink-0 flex items-center gap-1">
        {SPEED_OPTIONS.map((s) => (
          <button
            key={s}
            onClick={() => onSetSpeed(s)}
            className="text-xs font-mono px-2 py-1 rounded-full border border-border transition-colors"
            style={
              speed === s
                ? { background: 'var(--color-primary)', color: '#fff', borderColor: 'var(--color-primary)' }
                : { background: 'transparent', color: 'var(--color-muted)' }
            }
          >
            {s}×
          </button>
        ))}
      </div>

      {/* Fullscreen toggle */}
      <button
        onClick={toggleFullscreen}
        className="flex-shrink-0 flex items-center justify-center w-7 h-7 rounded border border-border hover:bg-surface-2 transition-colors"
        aria-label={isFullscreen ? 'Exit fullscreen' : 'Enter fullscreen'}
      >
        {isFullscreen
          ? <Minimize2 className="w-3.5 h-3.5 text-muted" />
          : <Maximize2 className="w-3.5 h-3.5 text-muted" />
        }
      </button>
    </div>
  )
}
