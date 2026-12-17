export interface ShiftInfo {
  code: string
  start: string
  end: string
  break_minutes: number
}

export function useShifts() {
  // Shift times from the factory settings, fetched once and shared by every page
  const { data } = useFetch<{ shifts: ShiftInfo[], working_days: string[] }>('/api/dashboard/shifts', { key: 'shifts' })
  const shifts = computed(() => data.value?.shifts ?? [])

  function partOfDay(start: string): string {
    const hour = Number(start.split(':')[0])
    if (hour >= 5 && hour < 12) return 'morning'
    if (hour >= 12 && hour < 19) return 'afternoon'
    return 'night'
  }

  function describe(code: string | null | undefined): string {
    if (!code) return 'Whole day, not tied to one shift'
    const shift = shifts.value.find(s => s.code === code)
    if (!shift) return `Shift ${code}`
    return `Shift ${code}: ${shift.start}–${shift.end} (${partOfDay(shift.start)})`
  }

  return { shifts, describe, partOfDay }
}
