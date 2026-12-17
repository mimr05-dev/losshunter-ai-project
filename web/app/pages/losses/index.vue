<script setup lang="ts">
const route = useRoute()
const filters = reactive({
  start: (route.query.start as string) || '',
  end: (route.query.end as string) || '',
  line: (route.query.line as string) || '',
  machine: (route.query.machine as string) || '',
  loss_type: (route.query.loss_type as string) || '',
  severity: (route.query.severity as string) || '',
  status: (route.query.status as string) || '',
  cause: (route.query.cause as string) || '',
  sort: (route.query.sort as string) || 'rm',
  page: 1,
})
const query = computed(() => Object.fromEntries(Object.entries({ ...filters, page_size: 25 }).filter(([, v]) => v !== '')))
const { data, error, pending } = await useFetch<{ total: number, items: any[] }>('/api/losses', { query })
const { data: causeList } = await useFetch<{ causes: { code: string, label: string }[] }>('/api/losses/causes')
const causeLabels = computed(() => Object.fromEntries((causeList.value?.causes ?? []).map(c => [c.code, c.label])))
const pages = computed(() => Math.max(1, Math.ceil((data.value?.total ?? 0) / 25)))
watch(() => [filters.start, filters.end, filters.line, filters.machine, filters.loss_type, filters.severity, filters.status, filters.cause, filters.sort], () => {
  filters.page = 1
})
</script>

<template>
  <div class="space-y-4">
    <h1 class="text-2xl font-semibold tracking-tight">Losses</h1>
    <div class="card grid grid-cols-2 gap-3 md:grid-cols-5 lg:grid-cols-9">
      <div><label class="label">From</label><input v-model="filters.start" type="date" class="input"></div>
      <div><label class="label">To</label><input v-model="filters.end" type="date" class="input"></div>
      <div><label class="label">Line</label><input v-model.trim="filters.line" class="input" placeholder="L2"></div>
      <div><label class="label">Machine</label><input v-model.trim="filters.machine" class="input" placeholder="M2-03"></div>
      <div>
        <label class="label">Type</label>
        <select v-model="filters.loss_type" class="input">
          <option value="">All</option>
          <option v-for="(label, key) in LOSS_LABELS" :key="key" :value="key">{{ label }}</option>
        </select>
      </div>
      <div>
        <label class="label">Severity</label>
        <select v-model="filters.severity" class="input">
          <option value="">All</option><option value="urgent">Urgent</option><option value="abnormal">Above baseline</option><option value="normal">Normal</option>
        </select>
      </div>
      <div>
        <label class="label">Status</label>
        <select v-model="filters.status" class="input">
          <option value="">All</option><option value="open">Open</option><option value="waiting_decision">Waiting for decision</option><option value="approved">Approved</option><option value="corrected">Corrected</option><option value="waiting_fix">Waiting for fix</option><option value="resolved">Resolved</option><option value="dismissed">Dismissed</option>
        </select>
      </div>
      <div>
        <label class="label">Cause</label>
        <select v-model="filters.cause" class="input">
          <option value="">All</option>
          <optgroup label="Likely cause">
            <option v-for="c in causeList?.causes ?? []" :key="c.code" :value="c.code">{{ c.label }}</option>
          </optgroup>
          <optgroup label="No cause yet">
            <option value="pending">Waiting for AI</option>
            <option value="figures_only">Figures only</option>
            <option value="skipped">Routine</option>
          </optgroup>
        </select>
      </div>
      <div>
        <label class="label">Sort</label>
        <select v-model="filters.sort" class="input">
          <option value="rm">Biggest first</option><option value="date">Newest first</option><option value="date_asc">Oldest first</option>
        </select>
      </div>
    </div>

    <p v-if="error" class="card text-critical">{{ errorMessage(error) }}</p>
    <ShiftKey />
    <div class="card overflow-x-auto p-0">
      <table class="table">
        <thead>
          <tr><th>Date · shift</th><th>Machine</th><th>Type</th><th>Reason</th><th class="text-right">Minutes</th><th class="text-right">RM</th><th>Severity</th><th>Cause</th><th>Status</th></tr>
        </thead>
        <tbody>
          <tr v-for="loss in data?.items" :key="loss.id" class="hover:bg-paper">
            <td class="whitespace-nowrap">{{ loss.date }} <ShiftLabel :code="loss.shift" /></td>
            <td><NuxtLink :to="`/losses/${loss.id}`" class="font-medium hover:underline">{{ loss.machine }}</NuxtLink></td>
            <td>{{ LOSS_LABELS[loss.loss_type] }}</td>
            <td>{{ loss.reason_code ?? '-' }}</td>
            <td class="num text-right">{{ num(loss.minutes) }}</td>
            <td class="num text-right font-medium">{{ rm(loss.rm, 2) }}</td>
            <td><StatusBadge kind="severity" :value="loss.severity" /></td>
            <td><span v-if="loss.cause_code" :title="loss.cause_code">{{ causeLabels[loss.cause_code] ?? loss.cause_code }}</span><StatusBadge v-else kind="analysis" :value="loss.analysis_status" /></td>
            <td class="space-x-1 whitespace-nowrap"><StatusBadge kind="status" :value="loss.status" /><StatusBadge v-if="loss.resolved_at" kind="status" value="resolved" /><StatusBadge v-else-if="['approved', 'corrected'].includes(loss.status)" kind="status" value="waiting_fix" /></td>
          </tr>
          <tr v-if="!pending && !data?.items.length"><td colspan="9" class="py-6 text-center text-ink-soft">No losses match these filters.</td></tr>
        </tbody>
      </table>
    </div>
    <div class="flex items-center justify-between text-sm">
      <span class="text-ink-soft">{{ num(data?.total) }} losses</span>
      <div class="flex items-center gap-2">
        <button class="btn-secondary" :disabled="filters.page <= 1" @click="filters.page--">Previous</button>
        <span>Page {{ filters.page }} of {{ pages }}</span>
        <button class="btn-secondary" :disabled="filters.page >= pages" @click="filters.page++">Next</button>
      </div>
    </div>
  </div>
</template>
