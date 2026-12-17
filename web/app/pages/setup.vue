<script setup lang="ts">
definePageMeta({ layout: 'setup' })

const { user } = useUser()
const setup = useSetup()
const isAdmin = computed(() => user.value?.role === 'admin')

const { data: template } = await useFetch<any>('/api/setup/template', { immediate: isAdmin.value && setup.configured.value === false })
const config = ref<any>(null)
watch(template, (value) => {
  if (value && !config.value) config.value = structuredClone(toRaw(value))
}, { immediate: true })

const STEPS = ['Company and shifts', 'Electricity tariff', 'Lines and machines', 'Alarm codes', 'Alert limits', 'Reports', 'Review and save']
const step = ref(0)
const problems = ref<string[]>([])
const failure = ref('')
const busy = ref(false)
const finished = ref(false)

watch(config, () => {
  problems.value = []
}, { deep: true })

const MACHINE_NUMBERS = ['ideal_cycle_seconds', 'profit_per_part_rm', 'material_cost_per_part_rm', 'running_kw', 'idle_kw', 'standby_kw', 'standard_changeover_minutes']

function blank(value: unknown): boolean {
  return value === null || value === undefined || value === ''
}

function check(index: number): string[] {
  // Catches missing values before moving on; the backend checks everything again on save
  const c = config.value
  const found: string[] = []
  if (index === 0) {
    if (!c.company.name) found.push('Enter the company name.')
    if (!c.working_days.length) found.push('Tick at least one working day.')
    c.shifts.forEach((s: any) => {
      if (!s.code || !s.start || !s.end) found.push(`Shift ${s.code || '(no code)'} needs a code, start and end time.`)
    })
  }
  if (index === 1) {
    if (!(c.tariff.peak_rate_rm_per_kwh > 0) || !(c.tariff.off_peak_rate_rm_per_kwh > 0)) found.push('Enter the peak and off-peak rates.')
    if (blank(c.tariff.max_demand_rm_per_kw)) found.push('Enter the maximum demand charge (0 if your tariff has none).')
  }
  if (index === 2) {
    if (!c.lines.length) found.push('Add at least one line.')
    const codes: string[] = []
    c.lines.forEach((line: any) => {
      if (!line.code || !line.name) found.push(`Every line needs a code and a name (${line.code || 'new line'}).`)
      if (!line.machines.length) found.push(`Line ${line.code} needs at least one machine.`)
      line.machines.forEach((m: any) => {
        if (!m.code || !m.name) found.push(`A machine on line ${line.code} needs a code and a name.`)
        if (codes.includes(m.code)) found.push(`Machine code ${m.code} is used twice.`)
        codes.push(m.code)
        const missing = MACHINE_NUMBERS.filter(key => blank(m[key]))
        if (missing.length) found.push(`${m.code || 'A machine'}: fill in ${missing.join(', ').replaceAll('_', ' ')}.`)
      })
    })
  }
  if (index === 4) {
    if (Object.values(c.alerts).some(blank)) found.push('Fill in every alert limit.')
  }
  return found
}

function next() {
  problems.value = check(step.value)
  if (!problems.value.length) step.value++
}

function goTo(index: number) {
  // Steps already passed can be revisited freely; later steps need the earlier ones complete
  for (let i = 0; i < index; i++) {
    const found = check(i)
    if (found.length) {
      step.value = i
      problems.value = found
      return
    }
  }
  problems.value = []
  step.value = index
}

const machineTotal = computed(() => config.value?.lines.reduce((sum: number, line: any) => sum + line.machines.length, 0) ?? 0)

async function save() {
  // Saves config/factory.yaml through the same validated route as Factory settings
  failure.value = ''
  busy.value = true
  try {
    await $fetch('/api/admin/factory', { method: 'PUT', body: config.value })
    setup.configured.value = true
    finished.value = true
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
  <div class="space-y-6">
    <div v-if="setup.configured.value && !finished" class="card max-w-2xl space-y-3">
      <h1 class="text-2xl font-semibold">The factory is already set up</h1>
      <p class="text-sm text-ink-soft">Change lines, machines and limits on Factory settings.</p>
      <div class="flex gap-2">
        <NuxtLink to="/" class="btn-primary">Dashboard</NuxtLink>
        <NuxtLink v-if="isAdmin" to="/admin/settings" class="btn-secondary">Factory settings</NuxtLink>
      </div>
    </div>

    <div v-else-if="!isAdmin" class="card max-w-2xl space-y-3">
      <h1 class="text-2xl font-semibold">LossHunter is not set up yet</h1>
      <p class="text-sm text-ink-soft">An admin needs to enter the factory's lines and machines first. Ask your admin, then refresh this page.</p>
    </div>

    <div v-else-if="finished" class="card max-w-3xl space-y-4">
      <h1 class="text-2xl font-semibold">{{ config.company.name }} is set up</h1>
      <p class="text-sm text-ink-soft">{{ config.lines.length }} line(s) and {{ machineTotal }} machine(s) saved to <code>config/factory.yaml</code>. Next, connect your data:</p>
      <ol class="list-decimal space-y-2 pl-5 text-sm">
        <li><b>Upload files:</b> on Load data, download the template for each type (machine events, production counts, meter readings, shift notes, bills) and upload your CSV or Excel files.</li>
        <li><b>Connect systems:</b> machines and other systems can send the same data to the REST API with the <code>X-API-Key</code> header (<code>INGEST_API_KEY</code> in <code>.env</code>), or publish to MQTT. See <code>docs/connect-your-floor.md</code>.</li>
        <li><b>Add people:</b> on Users, create accounts for supervisors and managers and give each supervisor their lines.</li>
      </ol>
      <div class="flex flex-wrap gap-2">
        <NuxtLink to="/upload" class="btn-primary">Load data</NuxtLink>
        <NuxtLink to="/admin/users" class="btn-secondary">Users</NuxtLink>
        <NuxtLink to="/" class="btn-secondary">Dashboard</NuxtLink>
      </div>
    </div>

    <template v-else-if="config">
      <div>
        <h1 class="text-2xl font-semibold">Set up your factory</h1>
        <p class="text-sm text-ink-soft">
          Describe your own lines and machines. Everything can be changed later on Factory settings.
          To try LossHunter with a demo factory instead, run <code>python -m losshunter.cli simulate</code>.
        </p>
      </div>

      <ol class="flex flex-wrap gap-2 text-xs">
        <li v-for="(label, index) in STEPS" :key="label">
          <button
            type="button"
            class="rounded-full border px-3 py-1 transition-colors"
            :class="index === step ? 'border-accent bg-accent/10 text-accent' : index < step ? 'border-line text-ink' : 'border-line text-ink-soft'"
            @click="goTo(index)"
          >
            <span class="num">{{ index + 1 }}</span> {{ label }}
          </button>
        </li>
      </ol>

      <section class="card">
        <h2 class="mb-4 text-lg font-semibold">{{ STEPS[step] }}</h2>
        <FactoryCompany v-if="step === 0" v-model="config" />
        <FactoryTariff v-else-if="step === 1" v-model="config" />
        <FactoryLines v-else-if="step === 2" v-model="config" />
        <FactoryAlarms v-else-if="step === 3" v-model="config" />
        <FactoryAlerts v-else-if="step === 4" v-model="config" />
        <FactoryReports v-else-if="step === 5" v-model="config" />
        <div v-else class="space-y-3 text-sm">
          <p><b>{{ config.company.name }}</b> · {{ config.company.timezone }} · works {{ config.working_days.join(', ') }}</p>
          <p>Shifts: <span v-for="s in config.shifts" :key="s.code" class="mr-3"><b>{{ s.code }}</b> {{ s.start }}–{{ s.end }}</span></p>
          <p>Tariff: peak RM{{ config.tariff.peak_rate_rm_per_kwh }}/kWh, off-peak RM{{ config.tariff.off_peak_rate_rm_per_kwh }}/kWh, maximum demand RM{{ config.tariff.max_demand_rm_per_kw }}/kW</p>
          <div>
            <p>{{ config.lines.length }} line(s), {{ machineTotal }} machine(s):</p>
            <ul class="mt-1 list-disc pl-5">
              <li v-for="line in config.lines" :key="line.code"><b>{{ line.code }}</b> {{ line.name }}: {{ line.machines.map((m: any) => m.code).join(', ') }}</li>
            </ul>
          </div>
          <p>{{ Object.keys(config.alarm_codes).length }} alarm code(s). Urgent when a stop passes {{ config.alerts.long_stop_minutes }} minutes or a shift loses RM{{ config.alerts.shift_loss_rm }}.</p>
          <p v-if="!Object.keys(config.alarm_codes).length" class="text-warning">No alarm codes yet: machine events that carry a code will be rejected until the codes are added.</p>
        </div>
      </section>

      <div v-if="problems.length" class="card border-warning/40 bg-warning/10 text-sm text-warning">
        <p v-for="problem in problems" :key="problem">{{ problem }}</p>
      </div>
      <p v-if="failure" class="card text-sm text-critical">{{ failure }}</p>

      <div class="flex justify-between">
        <button type="button" class="btn-secondary" :disabled="step === 0" @click="step--; problems = []">Back</button>
        <button v-if="step < STEPS.length - 1" type="button" class="btn-primary" @click="next">Next</button>
        <button v-else type="button" class="btn-primary" :disabled="busy" @click="save">Save and finish</button>
      </div>
    </template>
  </div>
</template>
