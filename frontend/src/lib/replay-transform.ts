import type { ReplayTrack } from '@/api/types'

export interface CanvasTransform {
  dmToPixel: (x_dm: number, y_dm: number) => [number, number]
  scale: number
}

const PADDING = 40

export function computeTransform(
  track: ReplayTrack,
  canvasWidth: number,
  canvasHeight: number,
): CanvasTransform {
  const { min_x, max_x, min_y, max_y } = track.bounding_box

  const dataW = max_x - min_x || 1
  const dataH = max_y - min_y || 1

  const drawW = canvasWidth - PADDING * 2
  const drawH = canvasHeight - PADDING * 2

  const scale = Math.min(drawW / dataW, drawH / dataH)

  // Centre the scaled track inside the padded area
  const offsetX = PADDING + (drawW - dataW * scale) / 2
  const offsetY = PADDING + (drawH - dataH * scale) / 2

  function dmToPixel(x_dm: number, y_dm: number): [number, number] {
    const px = offsetX + (x_dm - min_x) * scale
    // Y is flipped: canvas Y increases downward, track Y increases upward
    const py = offsetY + (max_y - y_dm) * scale
    return [px, py]
  }

  return { dmToPixel, scale }
}
