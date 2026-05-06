const TEAM_COLORS: Record<string, string> = {
  // 2024 grid
  ferrari:       '#E8002D',
  red_bull:      '#3671C6',
  mercedes:      '#27F4D2',
  mclaren:       '#FF8000',
  aston_martin:  '#358C75',
  alpine:        '#FF87BC',
  williams:      '#64C4FF',
  rb:            '#6692FF',
  alphatauri:    '#4E7C9B',
  haas:          '#B6BABD',
  kick_sauber:   '#52E252',
  sauber:        '#52E252',
  alfa:          '#B12335',

  // Historical
  renault:       '#FFF500',
  lotus_f1:      '#FFB800',
  lotus:         '#FFB800',
  force_india:   '#FF80C7',
  racing_point:  '#F596C8',
  toro_rosso:    '#2B4562',
  jordan:        '#FFC906',
  brawn:         '#B8FF00',
  honda:         '#FFFFFF',
  bar:           '#FFFFFF',
  benetton:      '#006400',
  tyrrell:       '#003399',
  brabham:       '#006EBE',
  march:         '#FF6600',
  marussia:      '#AE1C28',
  manor:         '#AE1C28',
  virgin:        '#CC0000',
  hrt:           '#B2945A',
  caterham:      '#006F1D',
  mclaren_honda: '#FF8000',
}

export function getTeamColor(teamId: string): string {
  return TEAM_COLORS[teamId.toLowerCase()] ?? 'var(--color-muted)'
}
