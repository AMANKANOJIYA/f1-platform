import { useCallback, useEffect, useRef, useState } from 'react'

export type PlaybackSpeed = 0.5 | 1 | 2 | 4

export interface ReplayClockState {
  currentTimeMs: number
  cursors: Int32Array
  isPlaying: boolean
  speed: PlaybackSpeed
  play: () => void
  pause: () => void
  seek: (timeMs: number) => void
  setSpeed: (speed: PlaybackSpeed) => void
}

export function useReplayClock(
  durationMs: number,
  sampleIntervalMs: number,
  driverCount: number,
): ReplayClockState {
  const [isPlaying, setIsPlaying] = useState(false)
  const [speed, setSpeedState] = useState<PlaybackSpeed>(1)
  const [currentTimeMs, setCurrentTimeMs] = useState(0)

  // Cursors are a stable typed array mutated in-place by the RAF loop.
  // We expose it as state only to trigger re-renders when the loop ticks.
  const cursorsRef = useRef<Int32Array>(new Int32Array(driverCount))
  const [cursors, setCursors] = useState<Int32Array>(() => new Int32Array(driverCount))

  const lastFrameTimeRef = useRef<number | null>(null)
  const rafIdRef = useRef<number | null>(null)
  const isPlayingRef = useRef(false)
  const speedRef = useRef<PlaybackSpeed>(1)
  const currentTimeMsRef = useRef(0)

  // Keep refs in sync so the RAF closure always reads latest values
  useEffect(() => { isPlayingRef.current = isPlaying }, [isPlaying])
  useEffect(() => { speedRef.current = speed }, [speed])

  // Reset cursors when driver count changes (new race loaded)
  useEffect(() => {
    const next = new Int32Array(driverCount)
    cursorsRef.current = next
    setCursors(next)
    currentTimeMsRef.current = 0
    setCurrentTimeMs(0)
  }, [driverCount, sampleIntervalMs])

  const tick = useCallback((now: number) => {
    if (!isPlayingRef.current) return

    const last = lastFrameTimeRef.current ?? now
    lastFrameTimeRef.current = now

    const dtMs = (now - last) * speedRef.current
    const next = Math.min(currentTimeMsRef.current + dtMs, durationMs)
    currentTimeMsRef.current = next

    // Advance cursors
    const c = cursorsRef.current
    const interval = sampleIntervalMs
    for (let i = 0; i < c.length; i++) {
      while ((c[i] + 1) * interval < next) {
        c[i]++
      }
    }

    setCurrentTimeMs(next)
    // Share the same Int32Array reference — consumers must treat it as immutable snapshot
    setCursors(new Int32Array(c))

    if (next >= durationMs) {
      setIsPlaying(false)
      isPlayingRef.current = false
      lastFrameTimeRef.current = null
      return
    }

    rafIdRef.current = requestAnimationFrame(tick)
  }, [durationMs, sampleIntervalMs])

  useEffect(() => {
    if (isPlaying) {
      lastFrameTimeRef.current = null
      rafIdRef.current = requestAnimationFrame(tick)
    } else {
      if (rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current)
        rafIdRef.current = null
      }
      lastFrameTimeRef.current = null
    }
    return () => {
      if (rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current)
        rafIdRef.current = null
      }
    }
  }, [isPlaying, tick])

  const play = useCallback(() => setIsPlaying(true), [])
  const pause = useCallback(() => setIsPlaying(false), [])

  const seek = useCallback((timeMs: number) => {
    const clamped = Math.max(0, Math.min(timeMs, durationMs))
    currentTimeMsRef.current = clamped
    setCurrentTimeMs(clamped)

    const c = cursorsRef.current
    const idx = Math.floor(clamped / sampleIntervalMs)
    for (let i = 0; i < c.length; i++) {
      c[i] = idx
    }
    setCursors(new Int32Array(c))
  }, [durationMs, sampleIntervalMs])

  const setSpeed = useCallback((s: PlaybackSpeed) => {
    speedRef.current = s
    setSpeedState(s)
  }, [])

  return { currentTimeMs, cursors, isPlaying, speed, play, pause, seek, setSpeed }
}
