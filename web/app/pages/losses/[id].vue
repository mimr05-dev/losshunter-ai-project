<script setup lang="ts">
const route = useRoute()
const { can } = useUser()
const { describe } = useShifts()
const { data, error, refresh } = await useFetch<any>(`/api/losses/${route.params.id}`)

const busy = ref(false)
const message = ref('')
const failure = ref('')
const showCorrect = ref(false)
const correctCause = ref('')
const reason = ref('')
const showResolve = ref(false)
const resolutionNote = ref('')

const loss = computed(() => data.value?.loss)
const canResolve = computed(() => ['approved', 'corrected'].includes(loss.value?.status) && !loss.value?.resolved_at)
const evidenceList = computed(() => Object.entries(data.value?.evidence ?? {}) as [string, Record<string, any>][])

async function decide(action: 'approve' | 'dismiss' | 'wrong_cause') {
  // Sends the supervisor's decision; a correction is saved for the self-improvement loop
  busy.value = true
  failure.value = ''
  message.value = ''
  try {
    const body = action === 'wrong_cause' ? { action, correct_cause: correctCause.value, reason: reason.value } : { action }
    const result = await $fetch<any>(`/api/losses/${route.params.id}/decision`, { method: 'POST', body })
    message.value = result.rule_suggestion_id
      ? 'Saved. This is the third identical correction, so a rule has been suggested for an admin to approve.'
      : 'Decision saved.'
    showCorrect.value = false
    await refresh()
  }
  catch (err) {
    failure.value = errorMessage(err)
  }
  finally {
    busy.value = false
  }
}

async function resolve() {
  // Closes the loss once the mechanic has fixed the machine
  busy.value = true
  failure.value = ''
  message.value = ''
  try {
    await $fetch(`/api/losses/${route.params.id}/resolve`, { method: 'POST', body: { note: resolutionNote.value } })
    message.value = 'Marked resolved.'
    showResolve.value = false
    await refresh()
  }
  catch (err) {
    failure.value = errorMessage(err)
  }
  finally {
    busy.value = false
  }
}

async function analyse() {
  busy.value = true
  failure.value = ''
  try {
    await $fetch(`/api/losses/${route.params.id}/analyse`, { method: 'POST' })
    await refresh()
  }
  catch (err) {
    failure.value = errorMessage(err)
  }
  finally {
    busy.value = false
  }
}

function cited(id: string) {
  return (loss.value?.citations ?? []).includes(id)
}
</script>

<template>
  <div class="space-y-5">
    <NuxtLink to="/losses" class="text-sm text-ink-soft hover:text-ink">← All losses</NuxtLink>
    <p v-if="error" class="card text-critical">{{ errorMessage(error) }}</p>
    <template v-if="loss">
      <div class="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 class="text-2xl font-semibold tracking-tight">{{ loss.machine }} · {{ LOSS_LABELS[loss.loss_type] }}</h1>
          <p class="text-sm text-ink-soft">{{ data.machine_name }} · line {{ loss.line }} · {{ loss.date }} · {{ describe(loss.shift) }}</p>
        </div>
        <div class="flex flex-wrap gap-2">
          <StatusBadge kind="severity" :value="loss.severity" />
          <StatusBadge kind="status" :value="loss.status" />
          <StatusBadge v-if="loss.resolved_at" kind="status" value="resolved" />
          <StatusBadge v-else-if="canResolve" kind="status" value="waiting_fix" />
          <StatusBadge kind="analysis" :value="loss.analysis_status" />
        </div>
      </div>

      <div class="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <KpiTile label="Cost" :value="rm(loss.rm, 2)" :hint="loss.baseline_rm ? `Baseline ${rm(loss.baseline_rm, 2)} per shift` : 'No baseline yet'" />
        <KpiTile label="Minutes" :value="num(loss.minutes, Number.isInteger(loss.minutes) ? 0 : 1)" :hint="loss.stop_count ? `${loss.stop_count} ${loss.stop_count === 1 ? 'stop' : 'stops'}` : undefined" />
        <KpiTile label="Parts lost" :value="num(loss.lost_parts)" />
        <KpiTile label="Energy" :value="`${num(loss.kwh, 1)} kWh`" :hint="loss.loss_type === 'downtime' ? 'Used while stopped' : undefined" />
        <KpiTile label="Main reason" :value="loss.reason_code ?? '-'" />
      </div>

      <div v-if="loss.urgent_reasons?.length" class="card border-critical/40 bg-critical/10 text-sm">
        <p class="font-medium text-critical">▲ Urgent: {{ loss.urgent_reasons.join('; ') }}</p>
        <p v-if="data.alert" class="mt-1 text-ink-soft">Alert sent {{ data.alert.sent_at.replace('T', ' ').slice(0, 16) }} by {{ Object.keys(data.alert.channels).join(', ') }}.</p>
      </div>

      <div class="card">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h2 class="font-semibold">Likely cause</h2>
          <button v-if="loss.status === 'open'" class="btn-secondary" :disabled="busy" @click="analyse">Run the cause finder again</button>
        </div>
        <div v-if="loss.cause_code" class="mt-3 space-y-2">
          <p class="text-lg font-medium">{{ data.cause_label ?? loss.cause_code }} <span class="text-sm font-normal text-ink-soft">(confidence: {{ loss.confidence }})</span></p>
          <p class="text-sm">{{ loss.explanation }}</p>
          <p class="text-sm"><span class="font-medium">Suggested action:</span> {{ loss.suggested_action }}</p>
          <p class="text-xs text-ink-soft">Cites: {{ loss.citations.join(', ') }}</p>
        </div>
        <p v-else class="mt-3 text-sm text-ink-soft">
          No AI cause for this loss.
          <span v-if="loss.analysis_errors?.length">({{ loss.analysis_errors.join('; ') }})</span>
          The figures above are still exact.
        </p>

        <div v-if="loss.status === 'open' && can('supervisor', 'manager')" class="mt-4 flex flex-wrap gap-2 border-t border-line pt-4">
          <button v-if="loss.cause_code" class="btn-primary" :disabled="busy" @click="decide('approve')">Approve</button>
          <button class="btn-secondary" :disabled="busy" @click="decide('dismiss')">Dismiss</button>
          <button v-if="can('supervisor')" class="btn-danger" :disabled="busy" @click="showCorrect = !showCorrect">Wrong cause</button>
        </div>
        <div v-if="canResolve && can('supervisor', 'manager')" class="mt-4 border-t border-line pt-4">
          <p class="mb-2 text-sm text-ink-soft">Cause confirmed. Once the machine has been fixed, mark this loss resolved.</p>
          <button v-if="!showResolve" class="btn-primary" :disabled="busy" @click="showResolve = true">Mark resolved</button>
          <form v-else class="grid gap-3 md:grid-cols-3" @submit.prevent="resolve">
            <div class="md:col-span-2">
              <label class="label" for="resolution">What was done</label>
              <input id="resolution" v-model="resolutionNote" class="input" minlength="3" maxlength="500" required placeholder="Replaced thermocouple cable on zone 3">
            </div>
            <div class="flex items-end gap-2">
              <button class="btn-primary" :disabled="busy || resolutionNote.trim().length < 3">Save</button>
              <button type="button" class="btn-secondary" :disabled="busy" @click="showResolve = false">Cancel</button>
            </div>
          </form>
        </div>
        <div v-if="loss.resolved_at" class="mt-4 border-t border-line pt-4 text-sm">
          <p class="font-medium text-good">✔ Resolved {{ loss.resolved_at.replace('T', ' ').slice(0, 16) }}<span v-if="data.resolved_by"> by {{ data.resolved_by }}</span></p>
          <p class="mt-1">{{ loss.resolution_note }}</p>
        </div>
        <form v-if="showCorrect" class="mt-4 grid gap-3 md:grid-cols-3" @submit.prevent="decide('wrong_cause')">
          <div>
            <label class="label">Correct cause</label>
            <select v-model="correctCause" class="input" required>
              <option value="" disabled>Choose...</option>
              <option v-for="cause in data.allowed_causes" :key="cause.code" :value="cause.code" :disabled="cause.code === loss.cause_code">{{ cause.label }}</option>
            </select>
          </div>
          <div class="md:col-span-2">
            <label class="label">Reason</label>
            <input v-model="reason" class="input" maxlength="500" placeholder="What you found on the machine">
          </div>
          <div><button class="btn-primary" :disabled="busy || !correctCause">Save correction</button></div>
        </form>
        <p v-if="message" class="mt-3 text-sm text-good">{{ message }}</p>
        <p v-if="failure" class="mt-3 text-sm text-critical">{{ failure }}</p>
      </div>

      <div class="grid gap-5 lg:grid-cols-3">
        <div class="card lg:col-span-2">
          <h2 class="mb-3 font-semibold">Evidence</h2>
          <ul class="space-y-2">
            <li v-for="[id, record] in evidenceList" :key="id" class="rounded-lg border p-3 text-sm" :class="cited(id) ? 'border-ink' : 'border-line'">
              <p class="mb-1 font-mono text-xs" :class="cited(id) ? 'text-ink' : 'text-ink-soft'">{{ id }}<span v-if="cited(id)"> · cited</span></p>
              <p v-if="record.text" class="italic">"{{ record.text }}" <span class="not-italic text-ink-soft">— {{ record.author }}<span v-if="record.position"> ({{ record.position }})</span>, {{ record.date }} {{ record.shift }}</span></p>
              <p v-else-if="id.startsWith('event:')">{{ record.state }} {{ record.reason_code ?? '' }} {{ record.reason ? `(${record.reason})` : '' }} · {{ record.start }} to {{ record.end }} · {{ record.minutes }} min</p>
              <p v-else-if="id.startsWith('count:')">{{ num(record.total_count) }} made, {{ num(record.scrap_count) }} scrap, {{ num(record.good_count) }} good</p>
              <p v-else-if="id.startsWith('meter:')">{{ num(record.kwh_total, 1) }} kWh over {{ record.hours }} h</p>
              <p v-else-if="id.startsWith('history:')">Confirmed causes: {{ Object.entries(record.confirmed_causes).map(([k, v]) => `${k} ${v}x`).join(', ') }}</p>
              <p v-else-if="id.startsWith('case:')">Similar past case on {{ record.machine }}: AI said {{ record.ai_said }}, supervisor said <b>{{ record.supervisor_said }}</b> — {{ record.supervisor_reason }}</p>
              <p v-else-if="id.startsWith('rule:')">Approved rule v{{ record.version }}: {{ record.suggested_action }}</p>
              <p v-else-if="id.startsWith('loss:')">{{ record.window }} · {{ record.main_reason ?? 'no alarm' }}</p>
            </li>
          </ul>
        </div>
        <div class="space-y-5">
          <div v-if="data.pending_notes?.length" class="card">
            <h2 class="mb-2 font-semibold">Notes waiting for review</h2>
            <p class="mb-2 text-xs text-ink-soft">The AI has not read these yet. Approve them on Shift notes, then run the cause finder again.</p>
            <ul class="space-y-1 text-sm">
              <li v-for="note in data.pending_notes" :key="note.id"><span class="font-mono text-xs">{{ note.id }}</span>: {{ note.author }}<span v-if="note.position" class="text-ink-soft"> ({{ note.position }})</span></li>
            </ul>
            <NuxtLink to="/notes" class="btn-secondary mt-3">Review shift notes</NuxtLink>
          </div>
          <div v-if="data.quarantined_notes?.length" class="card">
            <h2 class="mb-2 font-semibold">Held back by the safety screen</h2>
            <p class="mb-2 text-xs text-ink-soft">These notes looked like instructions to the AI, so the AI never saw them.</p>
            <ul class="space-y-1 text-sm">
              <li v-for="note in data.quarantined_notes" :key="note.id"><span class="font-mono text-xs">{{ note.id }}</span>: {{ note.reasons.join(', ') }}</li>
            </ul>
          </div>
          <div class="card">
            <h2 class="mb-2 font-semibold">Cause history on this machine</h2>
            <p v-if="!Object.keys(data.cause_history).length" class="text-sm text-ink-soft">No confirmed causes yet for this alarm.</p>
            <ul v-else class="text-sm">
              <li v-for="(count, cause) in data.cause_history" :key="cause" class="flex justify-between"><span>{{ cause }}</span><span class="num">{{ count }}x</span></li>
            </ul>
          </div>
          <div v-if="data.corrections.length" class="card">
            <h2 class="mb-2 font-semibold">Corrections</h2>
            <ul class="space-y-1 text-sm">
              <li v-for="item in data.corrections" :key="item.at">{{ item.ai_cause ?? 'none' }} → <b>{{ item.correct_cause }}</b>: {{ item.reason }}</li>
            </ul>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
