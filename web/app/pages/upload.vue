<script setup lang="ts">
definePageMeta({ roles: ['manager', 'admin'] })

const KINDS = [
  { key: 'events', label: 'Machine events', hint: 'run, stop, changeover, idle or off, with alarm codes' },
  { key: 'counts', label: 'Production counts', hint: 'total and scrap per machine per shift' },
  { key: 'meter', label: 'Meter readings', hint: 'kWh per machine per 30 minutes' },
  { key: 'notes', label: 'Shift notes', hint: 'operators\' free-text notes (screened before the AI sees them)' },
  { key: 'bills', label: 'Bills (table)', hint: 'period, kWh, amount, maximum demand' },
]

const kind = ref('meter')
const file = ref<File | null>(null)
const billFile = ref<File | null>(null)
const result = ref<any>(null)
const billResult = ref<any>(null)
const failure = ref('')
const busy = ref(false)

async function upload() {
  // Sends a CSV or Excel file through the shared validation pipeline
  if (!file.value) return
  busy.value = true
  failure.value = ''
  result.value = null
  try {
    const form = new FormData()
    form.append('file', file.value)
    result.value = await $fetch(`/api/ingest/upload/${kind.value}`, { method: 'POST', body: form })
  }
  catch (err) {
    failure.value = errorMessage(err)
  }
  finally {
    busy.value = false
  }
}

async function uploadBill() {
  // Reads a bill image with OCR (or a .txt bill), checks every figure against the printed text and stores it
  if (!billFile.value) return
  busy.value = true
  failure.value = ''
  billResult.value = null
  try {
    const form = new FormData()
    form.append('file', billFile.value)
    billResult.value = await $fetch('/api/ingest/bill', { method: 'POST', body: form })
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
  <div class="max-w-4xl space-y-5">
    <div>
      <h1 class="text-2xl font-semibold tracking-tight">Load data</h1>
      <p class="text-sm text-ink-soft">Upload CSV or Excel files. Impossible values (negative counts, a machine running more than 24 hours a day, unknown machines) are rejected and listed. Machines can also send data by REST API or MQTT: see the "connect your production floor" guide.</p>
    </div>
    <div class="card space-y-4">
      <h2 class="font-semibold">CSV or Excel</h2>
      <div class="grid gap-2 md:grid-cols-5">
        <label v-for="option in KINDS" :key="option.key" class="cursor-pointer rounded-lg border p-3 text-sm" :class="kind === option.key ? 'border-ink' : 'border-line'">
          <input v-model="kind" type="radio" :value="option.key" class="sr-only">
          <span class="block font-medium">{{ option.label }}</span>
          <span class="text-xs text-ink-soft">{{ option.hint }}</span>
        </label>
      </div>
      <div class="flex flex-wrap items-center gap-3">
        <input type="file" accept=".csv,.xlsx" class="text-sm" @change="file = ($event.target as HTMLInputElement).files?.[0] ?? null">
        <button class="btn-primary" :disabled="!file || busy" @click="upload">Upload</button>
        <a :href="`/api/ingest/templates/${kind}`" class="text-sm underline">Download {{ kind }} template</a>
      </div>
      <div v-if="result" class="rounded-lg bg-paper p-3 text-sm">
        <p><b>{{ result.inserted }}</b> stored · {{ result.skipped }} already there · <b :class="result.rejected ? 'text-critical' : ''">{{ result.rejected }}</b> rejected · {{ result.quarantined }} held by the safety screen</p>
        <ul v-if="result.errors.length" class="mt-2 max-h-48 space-y-1 overflow-auto text-xs">
          <li v-for="item in result.errors" :key="item.row">Row {{ item.row }}: {{ item.errors.join('; ') }}</li>
        </ul>
      </div>
    </div>
    <div class="card space-y-3">
      <h2 class="font-semibold">Utility bill (photo or text)</h2>
      <p class="text-sm text-ink-soft">A photo (.png or .jpg) is read with OCR. Text inside the bill is screened for hidden instructions, and each figure is checked against the printed numbers.</p>
      <div class="flex flex-wrap items-center gap-3">
        <input type="file" accept=".png,.jpg,.jpeg,.txt" class="text-sm" @change="billFile = ($event.target as HTMLInputElement).files?.[0] ?? null">
        <button class="btn-primary" :disabled="!billFile || busy" @click="uploadBill">Read bill</button>
      </div>
      <div v-if="billResult" class="rounded-lg bg-paper p-3 text-sm">
        <p>{{ billResult.bill.period }}: {{ num(billResult.bill.kwh) }} kWh, {{ rm(billResult.bill.amount_rm, 2) }}, maximum demand {{ num(billResult.bill.max_demand_kw, 1) }} kW (read by {{ billResult.method }})</p>
        <p v-if="billResult.screen.status === 'quarantined'" class="mt-1 text-warning">The bill text contained instruction-like wording ({{ billResult.screen.reasons.join(', ') }}). The figures were stored; the text is kept away from the AI.</p>
      </div>
    </div>
    <p v-if="failure" class="card text-sm text-critical">{{ failure }}</p>
  </div>
</template>
