<script setup lang="ts">
definePageMeta({ roles: ['admin'] })

const { data, refresh } = await useFetch<any>('/api/admin/factory')
const config = ref<any>(null)
const raw = ref('')
const mode = ref<'form' | 'json'>('form')
const failure = ref('')
const message = ref('')
const busy = ref(false)
const detectRange = reactive({ start: '', end: '' })

watch(data, (value) => {
  if (value) {
    config.value = structuredClone(toRaw(value))
    raw.value = JSON.stringify(value, null, 2)
  }
}, { immediate: true })


async function save() {
  // Sends the settings to the backend, which validates everything before writing factory.yaml
  failure.value = ''
  message.value = ''
  busy.value = true
  try {
    const body = mode.value === 'json' ? JSON.parse(raw.value) : config.value
    const result = await $fetch<{ changed_sections: string[] }>('/api/admin/factory', { method: 'PUT', body })
    message.value = result.changed_sections.length ? `Saved. Changed: ${result.changed_sections.join(', ')}.` : 'Saved. Nothing changed.'
    await refresh()
  }
  catch (err) {
    failure.value = err instanceof SyntaxError ? `JSON is not valid: ${err.message}` : errorMessage(err)
  }
  finally {
    busy.value = false
  }
}

async function recalculate() {
  busy.value = true
  failure.value = ''
  try {
    const result = await $fetch<any>('/api/admin/detect', { method: 'POST', body: detectRange })
    message.value = `Recalculated ${result.metrics} shifts and ${result.losses} losses (${result.urgent} urgent).`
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
  <div v-if="config" class="max-w-5xl space-y-5">
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 class="text-2xl font-semibold tracking-tight">Factory settings</h1>
        <p class="text-sm text-ink-soft">These settings are stored in <code>config/factory.yaml</code>. Every save is validated, and the previous file is kept in <code>config/history</code>.</p>
      </div>
      <div class="flex gap-2">
        <button class="btn-secondary" @click="mode = mode === 'form' ? 'json' : 'form'; raw = JSON.stringify(config, null, 2)">{{ mode === 'form' ? 'Edit everything as JSON' : 'Back to the form' }}</button>
        <button class="btn-primary" :disabled="busy" @click="save">Save settings</button>
      </div>
    </div>
    <p v-if="failure" class="card text-sm text-critical">{{ failure }}</p>
    <p v-if="message" class="card text-sm text-good">{{ message }}</p>

    <textarea v-if="mode === 'json'" v-model="raw" class="input h-[600px] font-mono text-xs" spellcheck="false" />

    <template v-else>
      <section class="card">
        <h2 class="mb-3 font-semibold">Company and shifts</h2>
        <FactoryCompany v-model="config" />
      </section>
      <section class="card">
        <h2 class="mb-3 font-semibold">Electricity tariff</h2>
        <FactoryTariff v-model="config" />
      </section>
      <section class="card">
        <h2 class="mb-3 font-semibold">Lines and machines</h2>
        <FactoryLines v-model="config" />
      </section>
      <section class="card">
        <h2 class="mb-3 font-semibold">Alarm codes and stop reasons</h2>
        <FactoryAlarms v-model="config" />
      </section>
      <section class="card">
        <h2 class="mb-3 font-semibold">Urgent alert limits</h2>
        <FactoryAlerts v-model="config" />
      </section>
      <section class="card">
        <h2 class="mb-3 font-semibold">Reports</h2>
        <FactoryReports v-model="config" />
      </section>
      <div class="flex justify-end">
        <button class="btn-primary" :disabled="busy" @click="save">Save settings</button>
      </div>
    </template>

    <div class="card flex flex-wrap items-end gap-3">
      <h2 class="w-full font-semibold">Recalculate losses after changing settings</h2>
      <div><label class="label">From</label><input v-model="detectRange.start" type="date" class="input"></div>
      <div><label class="label">To</label><input v-model="detectRange.end" type="date" class="input"></div>
      <button class="btn-secondary" :disabled="busy || !detectRange.start || !detectRange.end" @click="recalculate">Recalculate</button>
    </div>
  </div>
</template>
