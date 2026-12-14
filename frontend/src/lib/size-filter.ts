export type SizeSort = 'relevance' | 'size_desc' | 'size_asc'

const UNIT_BYTES: Record<string, number> = {
  b: 1,
  k: 1_000,
  kb: 1_000,
  m: 1_000_000,
  mb: 1_000_000,
  g: 1_000_000_000,
  gb: 1_000_000_000,
}

/** Parse a size field; a bare number means megabytes. */
export function parseSizeInput(text: string): number | null | 'invalid' {
  const trimmed = text.trim().toLowerCase()
  if (!trimmed) return null
  const match = /^(\d+(?:\.\d+)?|\.\d+)\s*([a-z]*)$/.exec(trimmed)
  if (!match) return 'invalid'
  const unit = UNIT_BYTES[match[2] || 'mb']
  if (unit === undefined) return 'invalid'
  return Math.round(Number(match[1]) * unit)
}

export function formatBytes(bytes: number): string {
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let value = bytes
  let unitIndex = 0
  while (value >= 1000 && unitIndex < units.length - 1) {
    value /= 1000
    unitIndex += 1
  }
  const digits = unitIndex > 0 && value < 10 ? 1 : 0
  return `${value.toFixed(digits)} ${units[unitIndex]}`
}
