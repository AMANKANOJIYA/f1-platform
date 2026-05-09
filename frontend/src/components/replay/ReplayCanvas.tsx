import { useEffect, useRef, useCallback } from 'react'
import type { ReplayDriver, ReplayStartFinish, ReplayTrack } from '@/api/types'
import { computeTransform } from '@/lib/replay-transform'
import { drawTrack, drawStartFinishLine, applyTrailFade, drawCars } from '@/lib/replay-render'

const HIT_RADIUS_PX = 12

interface ReplayCanvasProps {
  track: ReplayTrack
  startFinish: ReplayStartFinish | null
  drivers: ReplayDriver[]
  cursors: Int32Array
  currentTimeMs: number
  onCarClick: (driverIdx: number) => void
  onCarHover: (driverIdx: number | null) => void
}

export function ReplayCanvas({
  track,
  startFinish,
  drivers,
  cursors,
  currentTimeMs,
  onCarClick,
  onCarHover,
}: ReplayCanvasProps) {
  const containerRef   = useRef<HTMLDivElement>(null)
  const visibleCanvasRef = useRef<HTMLCanvasElement>(null)
  const trackCanvasRef = useRef<OffscreenCanvas | null>(null)

  // Mutable render state — not React state; updated in render loop
  const lastValidPosRef = useRef<Float32Array>(new Float32Array(drivers.length * 2))
  const hitPositionsRef = useRef<Float32Array>(new Float32Array(drivers.length * 2).fill(-1))
  const prevHoveredRef  = useRef<number | null>(null)

  // Reset last-valid buffer when driver set changes
  useEffect(() => {
    lastValidPosRef.current = new Float32Array(drivers.length * 2)
    hitPositionsRef.current = new Float32Array(drivers.length * 2).fill(-1)
  }, [drivers.length])

  const buildTrackLayer = useCallback((width: number, height: number) => {
    const offscreen = new OffscreenCanvas(width, height)
    const ctx = offscreen.getContext('2d')
    if (!ctx) return offscreen
    const transform = computeTransform(track, width, height)
    drawTrack(ctx as unknown as CanvasRenderingContext2D, track, transform, width, height)
    if (startFinish) {
      drawStartFinishLine(ctx as unknown as CanvasRenderingContext2D, startFinish, transform)
    }
    return offscreen
  }, [track, startFinish])

  // Resize / init via ResizeObserver
  useEffect(() => {
    const container = containerRef.current
    const canvas    = visibleCanvasRef.current
    if (!container || !canvas) return

    let debounceTimer: ReturnType<typeof setTimeout> | null = null

    const resize = () => {
      const { width, height } = container.getBoundingClientRect()
      const w = Math.floor(width)
      const h = Math.floor(height)
      if (w === 0 || h === 0) return

      canvas.width  = w
      canvas.height = h
      trackCanvasRef.current = buildTrackLayer(w, h)

      const ctx = canvas.getContext('2d')
      if (!ctx) return
      ctx.fillStyle = 'var(--color-bg)'
      ctx.fillRect(0, 0, w, h)
      if (trackCanvasRef.current) ctx.drawImage(trackCanvasRef.current, 0, 0)
    }

    const observer = new ResizeObserver(() => {
      if (debounceTimer) clearTimeout(debounceTimer)
      debounceTimer = setTimeout(resize, 200)
    })
    observer.observe(container)
    resize()

    return () => {
      observer.disconnect()
      if (debounceTimer) clearTimeout(debounceTimer)
    }
  }, [buildTrackLayer])

  // Render each frame
  useEffect(() => {
    const canvas = visibleCanvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    const w = canvas.width; const h = canvas.height
    if (w === 0 || h === 0) return

    applyTrailFade(ctx, w, h)
    if (trackCanvasRef.current) ctx.drawImage(trackCanvasRef.current, 0, 0)

    const transform = computeTransform(track, w, h)
    hitPositionsRef.current = drawCars(
      ctx, drivers, cursors, transform,
      currentTimeMs, startFinish, lastValidPosRef.current,
    )
  }, [cursors, track, startFinish, drivers, currentTimeMs])

  // Hit-test helper: returns driver index within HIT_RADIUS_PX, or null
  const hitTest = useCallback((canvasX: number, canvasY: number): number | null => {
    const hits = hitPositionsRef.current
    let best: number | null = null
    let bestDist = HIT_RADIUS_PX * HIT_RADIUS_PX
    for (let i = 0; i < drivers.length; i++) {
      const dx = hits[i * 2] - canvasX
      const dy = hits[i * 2 + 1] - canvasY
      const d2 = dx * dx + dy * dy
      if (d2 < bestDist) { bestDist = d2; best = i }
    }
    return best
  }, [drivers.length])

  const handleMouseMove = useCallback((e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = visibleCanvasRef.current
    if (!canvas) return
    const rect = canvas.getBoundingClientRect()
    const scaleX = canvas.width  / rect.width
    const scaleY = canvas.height / rect.height
    const cx = (e.clientX - rect.left) * scaleX
    const cy = (e.clientY - rect.top)  * scaleY
    const idx = hitTest(cx, cy)
    // Only call setState when hovered driver actually changes
    if (idx !== prevHoveredRef.current) {
      prevHoveredRef.current = idx
      onCarHover(idx)
    }
  }, [hitTest, onCarHover])

  const handleMouseLeave = useCallback(() => {
    if (prevHoveredRef.current !== null) {
      prevHoveredRef.current = null
      onCarHover(null)
    }
  }, [onCarHover])

  const handleClick = useCallback((e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = visibleCanvasRef.current
    if (!canvas) return
    const rect = canvas.getBoundingClientRect()
    const scaleX = canvas.width  / rect.width
    const scaleY = canvas.height / rect.height
    const cx = (e.clientX - rect.left) * scaleX
    const cy = (e.clientY - rect.top)  * scaleY
    const idx = hitTest(cx, cy)
    if (idx !== null) onCarClick(idx)
  }, [hitTest, onCarClick])

  return (
    <div
      ref={containerRef}
      className="relative w-full h-full min-h-0"
      style={{ background: 'var(--color-bg)' }}
    >
      <canvas
        ref={visibleCanvasRef}
        className="absolute inset-0 w-full h-full"
        style={{ display: 'block', cursor: 'crosshair' }}
        onMouseMove={handleMouseMove}
        onMouseLeave={handleMouseLeave}
        onClick={handleClick}
      />
    </div>
  )
}
