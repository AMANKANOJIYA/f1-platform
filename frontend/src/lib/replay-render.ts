import type { ReplayDriver, ReplayStartFinish, ReplayTrack } from '@/api/types'
import type { CanvasTransform } from './replay-transform'
import { computeGridSlot } from './grid-positions'

const DOT_RADIUS = 8
const OUTLINE_WIDTH = 1.5
const LABEL_FONT = '11px "Titillium Web", sans-serif'
const TRAIL_FILL = 'rgba(15, 15, 20, 0.18)'
const TRACK_WIDTH = 8
const SF_LINE_HALF = 40  // dm — start/finish line extends 40dm each side of center
const GRID_PRE_RACE_MS = 30_000

function isClosed(centerline: [number, number][]): boolean {
  if (centerline.length < 2) return false
  const [x0, y0] = centerline[0]
  const [xn, yn] = centerline[centerline.length - 1]
  const dx = x0 - xn; const dy = y0 - yn
  return Math.sqrt(dx * dx + dy * dy) < 100
}

export function drawTrack(
  ctx: CanvasRenderingContext2D,
  track: ReplayTrack,
  transform: CanvasTransform,
  canvasWidth: number,
  canvasHeight: number,
): void {
  ctx.clearRect(0, 0, canvasWidth, canvasHeight)
  const { centerline } = track
  if (centerline.length === 0) return

  ctx.beginPath()
  const [sx, sy] = transform.dmToPixel(centerline[0][0], centerline[0][1])
  ctx.moveTo(sx, sy)
  for (let i = 1; i < centerline.length; i++) {
    const [px, py] = transform.dmToPixel(centerline[i][0], centerline[i][1])
    ctx.lineTo(px, py)
  }
  if (isClosed(centerline)) ctx.closePath()

  ctx.strokeStyle = 'var(--color-border)'
  ctx.lineWidth = TRACK_WIDTH
  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'
  ctx.stroke()
}

export function drawStartFinishLine(
  ctx: CanvasRenderingContext2D,
  sf: ReplayStartFinish,
  transform: CanvasTransform,
): void {
  // Perpendicular to heading = rotate 90°: (-heading_dy, heading_dx)
  const perpDx = -sf.heading_dy
  const perpDy =  sf.heading_dx

  const [cx, cy] = transform.dmToPixel(sf.x_dm, sf.y_dm)
  // Pixel scale: use the transform's scale factor to convert dm offset → px
  const scaledHalf = SF_LINE_HALF * transform.scale

  ctx.save()
  ctx.beginPath()
  ctx.moveTo(cx + perpDx * scaledHalf, cy - perpDy * scaledHalf)
  ctx.lineTo(cx - perpDx * scaledHalf, cy + perpDy * scaledHalf)
  ctx.strokeStyle = 'var(--color-primary)'
  ctx.lineWidth = 3
  ctx.lineCap = 'round'
  ctx.stroke()
  ctx.restore()
}

export function applyTrailFade(
  ctx: CanvasRenderingContext2D,
  canvasWidth: number,
  canvasHeight: number,
): void {
  ctx.fillStyle = TRAIL_FILL
  ctx.fillRect(0, 0, canvasWidth, canvasHeight)
}

function isDnf(finalStatus: string): boolean {
  return finalStatus !== 'Finished' && !finalStatus.startsWith('+')
}

function drawDot(
  ctx: CanvasRenderingContext2D,
  px: number,
  py: number,
  color: string,
  opacity: number,
): void {
  ctx.save()
  ctx.globalAlpha = opacity
  ctx.beginPath()
  ctx.arc(px, py, DOT_RADIUS, 0, Math.PI * 2)
  ctx.fillStyle = color
  ctx.fill()
  ctx.strokeStyle = '#ffffff'
  ctx.lineWidth = OUTLINE_WIDTH
  ctx.stroke()
  ctx.restore()
}

function drawLabel(
  ctx: CanvasRenderingContext2D,
  code: string,
  px: number,
  py: number,
  color: string,
  opacity: number,
): void {
  ctx.save()
  ctx.globalAlpha = opacity
  ctx.font = LABEL_FONT
  ctx.textAlign = 'center'
  ctx.textBaseline = 'bottom'
  ctx.fillStyle = color
  ctx.strokeStyle = '#000000'
  ctx.lineWidth = 1
  ctx.strokeText(code, px, py - DOT_RADIUS - 2)
  ctx.fillText(code, px, py - DOT_RADIUS - 2)
  ctx.restore()
}

function drawDnfX(
  ctx: CanvasRenderingContext2D,
  px: number,
  py: number,
): void {
  ctx.save()
  ctx.font = 'bold 9px "JetBrains Mono", monospace'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillStyle = '#ff3d00'
  ctx.fillText('✕', px, py)
  ctx.restore()
}

function drawPitBadge(
  ctx: CanvasRenderingContext2D,
  px: number,
  py: number,
): void {
  ctx.save()
  ctx.font = 'bold 8px "JetBrains Mono", monospace'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'top'
  ctx.fillStyle = '#FFD600'
  ctx.fillText('PIT', px, py + DOT_RADIUS + 3)
  ctx.restore()
}

// Returns a flat Float32Array: [x0, y0, x1, y1, ...] — one pair per driver.
// -1/-1 means driver was not rendered (not visible on canvas this frame).
export function drawCars(
  ctx: CanvasRenderingContext2D,
  drivers: ReplayDriver[],
  cursors: Int32Array,
  transform: CanvasTransform,
  currentTimeMs: number,
  startFinish: ReplayStartFinish | null,
  lastValidPos: Float32Array,
): Float32Array {
  const hitPositions = new Float32Array(drivers.length * 2).fill(-1)
  const LABEL_PROXIMITY = 25

  // Per-driver render info collected in pass 1, used for labels in pass 2
  const rendered: {
    idx: number; px: number; py: number; opacity: number
    usedGrid: boolean; usedFreeze: boolean; dnf: boolean
    position: number
  }[] = []

  // Pass 1: compute positions, draw dots, collect render info
  for (let i = 0; i < drivers.length; i++) {
    const driver = drivers[i]
    const cursor = cursors[i]

    if (cursor < 0 || cursor >= driver.x.length) continue

    const x_dm = driver.x[cursor]
    const y_dm = driver.y[cursor]
    const status = driver.status[cursor]
    const isZero = x_dm === 0 && y_dm === 0

    let renderX = x_dm
    let renderY = y_dm
    let usedGrid = false
    let usedFreeze = false

    if (isZero) {
      if (currentTimeMs < GRID_PRE_RACE_MS && status === 0 && startFinish) {
        const slot = computeGridSlot(startFinish, driver.grid_position)
        renderX = slot.x_dm
        renderY = slot.y_dm
        usedGrid = true
      } else if (currentTimeMs >= GRID_PRE_RACE_MS) {
        const lx = lastValidPos[i * 2]
        const ly = lastValidPos[i * 2 + 1]
        if (lx === 0 && ly === 0) continue
        renderX = lx
        renderY = ly
        usedFreeze = true
      } else {
        continue
      }
    } else {
      lastValidPos[i * 2]     = x_dm
      lastValidPos[i * 2 + 1] = y_dm
    }

    if (!usedGrid && !usedFreeze && status !== 0) continue

    const [px, py] = transform.dmToPixel(renderX, renderY)
    hitPositions[i * 2]     = px
    hitPositions[i * 2 + 1] = py

    const dnf = isDnf(driver.final_status)
    const opacity = (usedFreeze && dnf) ? 0.4 : 1.0
    const position = driver.final_position ?? 99

    drawDot(ctx, px, py, driver.team_color, opacity)

    if (usedFreeze && dnf) drawDnfX(ctx, px, py)
    if (usedGrid && driver.grid_position === null) drawPitBadge(ctx, px, py)

    rendered.push({ idx: i, px, py, opacity, usedGrid, usedFreeze, dnf, position })
  }

  // Pass 2: anti-collision labels — hide label if a higher-positioned car is within 25px
  for (const me of rendered) {
    let hide = false
    for (const other of rendered) {
      if (other.idx === me.idx) continue
      if (other.position >= me.position) continue
      const dx = me.px - other.px
      const dy = me.py - other.py
      if (dx * dx + dy * dy < LABEL_PROXIMITY * LABEL_PROXIMITY) {
        hide = true
        break
      }
    }
    if (!hide) {
      const driver = drivers[me.idx]
      drawLabel(ctx, driver.code, me.px, me.py, driver.team_color, me.opacity)
    }
  }

  return hitPositions
}
