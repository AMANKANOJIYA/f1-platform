// Tire compound colors are domain constants (FIA/Pirelli convention), not design tokens.
const COMPOUND_COLORS: Record<string, string> = {
  SOFT:         '#E8002D',
  MEDIUM:       '#FFD600',
  HARD:         '#FFFFFF',
  INTERMEDIATE: '#39B54A',
  WET:          '#0067FF',
}

export function getTireColor(compound: string | null | undefined): string {
  if (!compound) return '#666677'
  return COMPOUND_COLORS[compound.toUpperCase()] ?? '#666677'
}
