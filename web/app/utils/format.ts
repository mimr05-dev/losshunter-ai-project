export function rm(value: number | null | undefined, decimals = 0): string {
  // Formats a ringgit amount, for example RM14,200
  if (value === null || value === undefined) return '-'
  return `RM${value.toLocaleString('en-MY', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}`
}

export function pct(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined) return '-'
  return `${(value * 100).toFixed(decimals)}%`
}

export function num(value: number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined) return '-'
  return value.toLocaleString('en-MY', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
}

export function shortDate(value: string | null | undefined): string {
  if (!value) return '-'
  return new Date(value).toLocaleDateString('en-MY', { day: 'numeric', month: 'short', year: 'numeric' })
}

export const LOSS_LABELS: Record<string, string> = {
  downtime: 'Downtime',
  slow_running: 'Slow running',
  scrap: 'Scrap',
  idle_energy: 'Idle energy',
}

export function errorMessage(error: unknown): string {
  // Pulls the backend's readable message out of a failed $fetch call
  const err = error as { data?: { data?: { detail?: unknown }, detail?: unknown }, statusMessage?: string, message?: string }
  const detail = err?.data?.data?.detail ?? err?.data?.detail
  if (Array.isArray(detail)) {
    return detail.map(item => (typeof item === 'string' ? item : `${item.field ? `${item.field}: ` : ''}${item.message ?? JSON.stringify(item)}`)).join('; ')
  }
  if (typeof detail === 'string') return detail
  return err?.statusMessage || err?.message || 'Something went wrong'
}
