import type { ReplayStartFinish } from '@/api/types'

// Each grid slot is 80dm (~8m) behind the previous one along the track heading.
// Alternating lateral stagger of ±20dm (~2m): odd positions left, even positions right.
// Perpendicular direction (lateral) = 90° rotation of heading unit vector.
const SLOT_LONGITUDINAL_STEP = 80  // dm per grid slot
const SLOT_LATERAL_OFFSET = 20     // dm left/right stagger

// Pit-lane start: 50dm forward, 80dm to the right of track
const PIT_LONGITUDINAL = 50
const PIT_LATERAL = 80

export interface GridPoint {
  x_dm: number
  y_dm: number
  isPitLane: boolean
}

export function computeGridSlot(
  sf: ReplayStartFinish,
  gridPosition: number | null,
): GridPoint {
  if (gridPosition === null) {
    // Pit-lane start: ahead of the line, to the right
    return {
      x_dm: sf.x_dm + PIT_LONGITUDINAL * sf.heading_dx + PIT_LATERAL * (-sf.heading_dy),
      y_dm: sf.y_dm + PIT_LONGITUDINAL * sf.heading_dy + PIT_LATERAL * sf.heading_dx,
      isPitLane: true,
    }
  }

  const longitudinal = -gridPosition * SLOT_LONGITUDINAL_STEP
  // odd positions → left (-), even positions → right (+)
  const lateral = (gridPosition % 2 === 0 ? 1 : -1) * SLOT_LATERAL_OFFSET

  return {
    x_dm: sf.x_dm + longitudinal * sf.heading_dx + lateral * (-sf.heading_dy),
    y_dm: sf.y_dm + longitudinal * sf.heading_dy + lateral * sf.heading_dx,
    isPitLane: false,
  }
}
