import { useEffect, useRef, useState } from 'react'
import type { ReplayDriver, ReplayLap } from '@/api/types'

export interface DriverDerivedState {
  currentLap: number | null      // 1-based lap number at currentTimeMs
  currentLapData: ReplayLap | null
  position: number               // 1-based ranking by distance traveled
  distanceTraveled: number
}

export interface ReplayDerivedState {
  perDriver: DriverDerivedState[]
}

// Cumulative-sum scan to find the lap covering currentTimeMs.
function lapForTime(laps: ReplayLap[], currentTimeMs: number): number | null {
  if (laps.length === 0) return null
  let cumulative = 0
  for (const lap of laps) {
    cumulative += lap.lap_time_ms ?? 0
    if (cumulative > currentTimeMs) return lap.lap_number
  }
  return laps[laps.length - 1].lap_number
}

function computeDistance(driver: ReplayDriver, cursor: number): number {
  let dist = 0
  for (let j = 1; j <= cursor && j < driver.x.length; j++) {
    if (driver.status[j] !== 0) continue
    const x0 = driver.x[j - 1]; const y0 = driver.y[j - 1]
    const x1 = driver.x[j];     const y1 = driver.y[j]
    if (x0 === 0 && y0 === 0) continue
    if (x1 === 0 && y1 === 0) continue
    const dx = x1 - x0; const dy = y1 - y0
    dist += Math.sqrt(dx * dx + dy * dy)
  }
  return dist
}

const TICK_MS = 500

export function useReplayDerivedState(
  drivers: ReplayDriver[],
  cursors: Int32Array,
  currentTimeMs: number,
): ReplayDerivedState {
  // Seed with a real computation so first render is correct
  const [state, setState] = useState<ReplayDerivedState>(() =>
    derive(drivers, cursors, currentTimeMs)
  )

  // Keep latest values available inside the interval without re-creating it
  const driversRef = useRef(drivers)
  const cursorsRef = useRef(cursors)
  const timeRef    = useRef(currentTimeMs)
  driversRef.current = drivers
  cursorsRef.current = cursors
  timeRef.current    = currentTimeMs

  useEffect(() => {
    const id = setInterval(() => {
      setState(derive(driversRef.current, cursorsRef.current, timeRef.current))
    }, TICK_MS)
    return () => clearInterval(id)
    // Intentionally empty deps: interval is stable; refs carry live values.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return state
}

function derive(
  drivers: ReplayDriver[],
  cursors: Int32Array,
  currentTimeMs: number,
): ReplayDerivedState {
  const distances = drivers.map((d, i) => ({
    idx: i,
    dist: computeDistance(d, Math.max(0, cursors[i] ?? 0)),
  }))

  // Sort descending by distance → position rank
  const sorted = [...distances].sort((a, b) => b.dist - a.dist)
  const positionOf = new Array<number>(drivers.length)
  sorted.forEach((entry, rank) => { positionOf[entry.idx] = rank + 1 })

  const perDriver: DriverDerivedState[] = drivers.map((d, i) => {
    const lapNum = lapForTime(d.laps, currentTimeMs)
    const lapData = lapNum != null ? (d.laps[lapNum - 1] ?? null) : null
    return {
      currentLap: lapNum,
      currentLapData: lapData,
      position: positionOf[i],
      distanceTraveled: distances[i].dist,
    }
  })

  return { perDriver }
}
