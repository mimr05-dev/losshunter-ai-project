<script setup lang="ts">
interface Summary {
  period: { start: string, end: string }
  latest_data_day: string
  lines: string[]
  line_names: Record<string, string>
  total_loss_rm: number
  loss_by_type_rm: Record<string, number>
  overall: { oee: number | null, availability: number | null, performance: number | null, quality: number | null, kwh: number, energy_cost_rm: number, kwh_per_good_unit: number }
  oee_target: number
  per_line: Record<string, Summary['overall']>
  daily: { date: string, downtime: number, slow_running: number, scrap: number, idle_energy: number }[]
  urgent_losses: number
  urgent_unresolved: number
  alerts_sent: number
  open_decisions: number
  override_rate: { month: string, approved: number, corrected: number, override_rate: number | null }[]
}

interface Live {
  latest_data_day: string | null
  latest_reading: string | null
  losses: { id: number, machine: string, loss_type: string, rm: number, severity: string, status: string, cause_code: string | null }[]
}

const start = ref('')
const end = ref('')
const query = computed(() => ({ start: start.value || undefined, end: end.value || undefined }))
const { data: summary, error, refresh } = await useFetch<Summary>('/api/dashboard/summary', { query })
const { data: live, refresh: refreshLive } = await useFetch<Live>('/api/dashboard/live')
const { data: urgent } = await useFetch<{ items: any[] }>('/api/losses', {
  query: computed(() => ({ status: 'open', analysed: true, sort: 'rm', page_size: 6, start: summary.value?.period.start, end: summary.value?.period.end })),
})

watch(summary, (value) => {
  if (value && !start.value) {
    start.value = value.period.start
    end.value = value.period.end
  }
}, { immediate: true })

let timer: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  // Polls live data every 30 seconds so supervisors see new losses without reloading
  timer = setInterval(() => {
    refreshLive()
    refresh()
  }, 30_000)
})
onBeforeUnmount(() => clearInterval(timer))

function setMonth(month: string) {
  const [year, m] = month.split('-').map(Number)
  start.value = `${month}-01`
  end.value = new Date(Date.UTC(year!, m!, 0)).toISOString().slice(0, 10)
}

const months = computed(() => {
  if (!summary.value) return []
  const last = new Date(summary.value.latest_data_day)
  return [0, 1, 2].map((back) => {
    const d = new Date(Date.UTC(last.getUTCFullYear(), last.getUTCMonth() - back, 1))
    return d.toISOString().slice(0, 7)
  }).reverse()
})

const period = computed(() => ({ start: summary.value?.period.start, end: summary.value?.period.end }))

function openLosses(date: string, lossType: string | null) {
  // Opens the Losses list for the clicked day, and loss type when a coloured segment was clicked
  navigateTo({ path: '/losses', query: { start: date, end: date, sort: 'rm', ...(lossType ? { loss_type: lossType } : {}) } })
}

const latestOverride = computed(() => summary.value?.override_rate.at(-1) ?? null)
const oeeTone = computed(() => {
  const oee = summary.value?.overall.oee
  if (oee === null || oee === undefined || !summary.value) return 'default'
  return oee >= summary.value.oee_target ? 'good' : 'warning'
})
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="text-2xl font-semibold tracking-tight">Where the money went</h1>
        <p class="text-sm text-ink-soft">
          Every figure is calculated by code from machine data. The AI only suggests likely causes; you decide.
        </p>
      </div>
      <div class="flex flex-wrap items-end gap-2">
        <button v-for="month in months" :key="month" class="btn-secondary" @click="setMonth(month)">{{ month }}</button>
        <div>
          <label class="label" for="start">From</label>
          <input id="start" v-model="start" type="date" class="input">
        </div>
        <div>
          <label class="label" for="end">To</label>
          <input id="end" v-model="end" type="date" class="input">
        </div>
      </div>
    </div>

    <p v-if="error" class="card text-critical">{{ errorMessage(error) }}</p>

    <template v-if="summary">
      <p v-if="summary.lines.length === 0" class="card text-sm">
        Your account has no production lines yet. Ask an admin to assign your lines.
      </p>
      <div class="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <KpiTile label="Total loss" :value="rm(summary.total_loss_rm)" :hint="`${summary.period.start} to ${summary.period.end}`" :to="{ path: '/losses', query: { ...period, sort: 'rm' } }" />
        <KpiTile
          label="OEE"
          :value="pct(summary.overall.oee)"
          :hint="`Target ${pct(summary.oee_target, 0)} · A ${pct(summary.overall.availability, 0)} · P ${pct(summary.overall.performance, 0)} · Q ${pct(summary.overall.quality, 0)}`"
          :tone="oeeTone"
          :to="{ path: '/machines', query: period }"
        />
        <KpiTile label="Urgent, not resolved" :value="num(summary.urgent_unresolved)" :hint="`${num(summary.urgent_losses - summary.urgent_unresolved)} of ${num(summary.urgent_losses)} urgent losses resolved`" :tone="summary.urgent_unresolved ? 'critical' : 'default'" :to="{ path: '/losses', query: { ...period, severity: 'urgent' } }" />
        <KpiTile label="Waiting for your decision" :value="num(summary.open_decisions)" hint="AI causes to approve or correct" :to="{ path: '/losses', query: { ...period, status: 'waiting_decision', sort: 'rm' } }" />
        <KpiTile
          label="AI causes corrected"
          :value="latestOverride?.override_rate != null ? pct(latestOverride.override_rate, 0) : '-'"
          :hint="latestOverride ? `${latestOverride.month}: ${latestOverride.corrected} of ${latestOverride.corrected + latestOverride.approved}` : 'No decisions yet'"
          :to="{ path: '/losses', query: { status: 'corrected', sort: 'date' } }"
        />
      </div>

      <div class="card">
        <div class="mb-2 flex items-baseline justify-between">
          <h2 class="font-semibold">Daily losses in RM</h2>
          <p class="text-xs text-ink-soft">Energy: {{ num(summary.overall.kwh) }} kWh · {{ rm(summary.overall.energy_cost_rm) }} · {{ num(summary.overall.kwh_per_good_unit, 3) }} kWh per good unit</p>
        </div>
        <LossChart :daily="summary.daily" @select="openLosses" />
      </div>

      <div class="grid gap-6 lg:grid-cols-2">
        <div class="card">
          <h2 class="mb-3 font-semibold">Needs your decision</h2>
          <p v-if="!urgent?.items.length" class="text-sm text-ink-soft">
            Nothing waiting. Losses appear here once the AI has proposed a cause.
          </p>
          <ul v-else class="divide-y divide-line">
            <li v-for="loss in urgent.items" :key="loss.id" class="flex items-center justify-between gap-3 py-2">
              <div class="min-w-0">
                <NuxtLink :to="`/losses/${loss.id}`" class="font-medium hover:underline">
                  {{ loss.machine }} · {{ LOSS_LABELS[loss.loss_type] }} · {{ loss.date }}
                </NuxtLink>
                <p class="truncate text-xs text-ink-soft">Likely cause: {{ loss.cause_code }} ({{ loss.confidence }})</p>
              </div>
              <div class="flex shrink-0 items-center gap-2">
                <StatusBadge kind="severity" :value="loss.severity" />
                <span class="num text-sm font-medium">{{ rm(loss.rm) }}</span>
              </div>
            </li>
          </ul>
        </div>

        <div class="card">
          <h2 class="mb-3 font-semibold">OEE by line</h2>
          <table class="table">
            <thead><tr><th>Line</th><th class="text-right">OEE</th><th class="text-right">Avail.</th><th class="text-right">Perf.</th><th class="text-right">Quality</th><th class="text-right">kWh/unit</th></tr></thead>
            <tbody>
              <tr v-for="(line, code) in summary.per_line" :key="code">
                <td><NuxtLink :to="{ path: '/losses', query: { line: code, start: summary.period.start, end: summary.period.end } }" class="font-medium hover:underline">{{ code }}</NuxtLink> <span class="text-xs text-ink-soft">{{ summary.line_names[code] }}</span></td>
                <td class="num text-right font-medium">{{ pct(line.oee) }}</td>
                <td class="num text-right">{{ pct(line.availability) }}</td>
                <td class="num text-right">{{ pct(line.performance) }}</td>
                <td class="num text-right">{{ pct(line.quality) }}</td>
                <td class="num text-right">{{ num(line.kwh_per_good_unit, 3) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="mb-3 flex items-baseline justify-between">
          <h2 class="font-semibold">Live</h2>
          <p class="text-xs text-ink-soft">Latest reading {{ live?.latest_reading?.replace('T', ' ').slice(0, 16) ?? '-' }} · refreshes every 30 s</p>
        </div>
        <table v-if="live?.losses.length" class="table">
          <thead><tr><th>Machine</th><th>Loss</th><th>Severity</th><th>Cause</th><th class="text-right">RM</th></tr></thead>
          <tbody>
            <tr v-for="loss in live.losses" :key="loss.id">
              <td><NuxtLink :to="`/losses/${loss.id}`" class="hover:underline">{{ loss.machine }}</NuxtLink></td>
              <td>{{ LOSS_LABELS[loss.loss_type] }}</td>
              <td><StatusBadge kind="severity" :value="loss.severity" /></td>
              <td>{{ loss.cause_code ?? '-' }}</td>
              <td class="num text-right">{{ rm(loss.rm) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="text-sm text-ink-soft">No losses on the latest day yet.</p>
      </div>
    </template>
  </div>
</template>
