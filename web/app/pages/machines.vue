<script setup lang="ts">
const route = useRoute()
const start = ref((route.query.start as string) || '')
const end = ref((route.query.end as string) || '')
const query = computed(() => ({ start: start.value || undefined, end: end.value || undefined }))
const { data, error } = await useFetch<{ period: { start: string, end: string }, machines: any[] }>('/api/dashboard/machines', { query })
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="text-2xl font-semibold tracking-tight">Machines</h1>
        <p v-if="data" class="text-sm text-ink-soft">{{ data.period.start }} to {{ data.period.end }}</p>
      </div>
      <div class="flex flex-wrap items-end gap-2">
        <div><label class="label" for="start">From</label><input id="start" v-model="start" type="date" class="input"></div>
        <div><label class="label" for="end">To</label><input id="end" v-model="end" type="date" class="input"></div>
      </div>
    </div>
    <p v-if="error" class="card text-critical">{{ errorMessage(error) }}</p>
    <div class="card overflow-x-auto p-0">
      <table class="table">
        <thead>
          <tr><th>Machine</th><th>Line</th><th>Now</th><th class="text-right">OEE</th><th class="text-right">Avail.</th><th class="text-right">Perf.</th><th class="text-right">Quality</th><th class="text-right">kWh</th><th class="text-right">kWh/unit</th><th class="text-right">Loss</th></tr>
        </thead>
        <tbody>
          <tr v-for="m in data?.machines" :key="m.code">
            <td><NuxtLink :to="{ path: '/losses', query: { machine: m.code, start: data?.period.start, end: data?.period.end, sort: 'rm' } }" class="font-medium hover:underline">{{ m.code }}</NuxtLink> <span class="text-xs text-ink-soft">{{ m.name }}</span></td>
            <td>{{ m.line }}</td>
            <td class="whitespace-nowrap text-xs">
              <span :class="m.current_state === 'run' ? 'glow-dot text-good' : m.current_state === 'stop' ? 'glow-dot text-critical' : 'text-ink-soft'">
                {{ m.current_state === 'run' ? '● running' : m.current_state === 'stop' ? '■ stopped' : `○ ${m.current_state ?? 'no data'}` }}
              </span>
              <span v-if="m.current_reason" class="text-ink-soft"> {{ m.current_reason }}</span>
            </td>
            <td class="num text-right font-medium">{{ pct(m.oee) }}</td>
            <td class="num text-right">{{ pct(m.availability) }}</td>
            <td class="num text-right">{{ pct(m.performance) }}</td>
            <td class="num text-right">{{ pct(m.quality) }}</td>
            <td class="num text-right">{{ num(m.kwh) }}</td>
            <td class="num text-right">{{ num(m.kwh_per_good_unit, 3) }}</td>
            <td class="num text-right font-medium">{{ rm(m.loss_rm) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
