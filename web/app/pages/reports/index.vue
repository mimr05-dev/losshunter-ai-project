<script setup lang="ts">
const { can } = useUser()
const { data, refresh } = await useFetch<{ items: any[] }>('/api/reports')
const kind = ref<'monthly' | 'weekly'>('monthly')
const period = ref('2026-11')
const busy = ref(false)
const failure = ref('')

async function build() {
  // Builds or rebuilds a report for the chosen period
  busy.value = true
  failure.value = ''
  try {
    const report = await $fetch<{ id: number }>('/api/reports/build', { method: 'POST', body: { kind: kind.value, period: period.value } })
    await refresh()
    await navigateTo(`/reports/${report.id}`)
  }
  catch (err) {
    failure.value = errorMessage(err)
  }
  finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="space-y-4">
    <h1 class="text-2xl font-semibold tracking-tight">Reports</h1>
    <form v-if="can('manager', 'admin')" class="card flex flex-wrap items-end gap-3" @submit.prevent="build">
      <div>
        <label class="label">Report</label>
        <select v-model="kind" class="input">
          <option value="monthly">Monthly loss report</option>
          <option value="weekly">Weekly summary</option>
        </select>
      </div>
      <div>
        <label class="label">{{ kind === 'monthly' ? 'Month (YYYY-MM)' : 'Week starting (YYYY-MM-DD)' }}</label>
        <input v-model.trim="period" class="input" :placeholder="kind === 'monthly' ? '2026-11' : '2026-11-23'">
      </div>
      <button class="btn-primary" :disabled="busy">Build report</button>
      <p v-if="failure" class="w-full text-sm text-critical">{{ failure }}</p>
    </form>
    <div class="card p-0">
      <table class="table">
        <thead><tr><th>Report</th><th>Period</th><th class="text-right">Total loss</th><th>Sent</th></tr></thead>
        <tbody>
          <tr v-for="report in data?.items" :key="report.id">
            <td><NuxtLink :to="`/reports/${report.id}`" class="font-medium hover:underline">{{ report.kind === 'monthly' ? 'Monthly loss report' : 'Weekly summary' }}</NuxtLink></td>
            <td>{{ report.period_start }} to {{ report.period_end }}</td>
            <td class="num text-right">{{ rm(report.total_loss_rm) }}</td>
            <td>{{ report.sent ? 'yes' : 'not yet' }}</td>
          </tr>
          <tr v-if="!data?.items.length"><td colspan="4" class="py-6 text-center text-ink-soft">No reports yet. Reports are built on the 1st of each month, or by a manager here.</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
