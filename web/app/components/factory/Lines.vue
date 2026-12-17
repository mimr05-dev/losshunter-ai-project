<script setup lang="ts">
const config = defineModel<any>({ required: true })

const MACHINE_FIELDS = [
  { key: 'ideal_cycle_seconds', label: 'Ideal cycle (s)', step: 0.1, help: 'Seconds to make one part at full speed. From the machine datasheet, or the best shift you have recorded.' },
  { key: 'profit_per_part_rm', label: 'Profit per part (RM)', step: 0.01, help: 'Selling price minus material and direct cost of one good part. Ask finance. Prices lost output.' },
  { key: 'material_cost_per_part_rm', label: 'Material per part (RM)', step: 0.01, help: 'Material thrown away with each scrapped part. From the bill of materials.' },
  { key: 'running_kw', label: 'Running kW', step: 0.1, help: 'Average power while producing. From a power meter, or roughly 70% of the nameplate kW.' },
  { key: 'idle_kw', label: 'Idle kW', step: 0.1, help: 'Power when switched on but not producing, for example heaters and pumps still running.' },
  { key: 'standby_kw', label: 'Standby kW', step: 0.1, help: 'Power in standby or switched off at the panel. Energy above this counts as idle energy.' },
  { key: 'standard_changeover_minutes', label: 'Changeover (min)', step: 1, help: 'Agreed time to change product or tooling. Changeovers longer than this count as a loss.' },
]

const machineCount = computed(() => config.value.lines.reduce((sum: number, line: any) => sum + line.machines.length, 0))

function allMachineCodes(): string[] {
  return config.value.lines.flatMap((line: any) => line.machines.map((m: any) => m.code))
}

function uniqueCode(base: string, taken: string[]): string {
  // Adds the first free number, for example M2-03 when M2-01 and M2-02 exist
  for (let n = 1; n < 1000; n++) {
    const code = `${base}${String(n).padStart(2, '0')}`
    if (!taken.includes(code)) return code
  }
  return `${base}${Date.now()}`
}

function blankMachine(lineIndex: number) {
  return {
    code: uniqueCode(`M${lineIndex + 1}-`, allMachineCodes()),
    name: '',
    ideal_cycle_seconds: null,
    profit_per_part_rm: null,
    material_cost_per_part_rm: null,
    running_kw: null,
    idle_kw: null,
    standby_kw: null,
    standard_changeover_minutes: null,
  }
}

function addLine() {
  const codes = config.value.lines.map((line: any) => line.code)
  let n = config.value.lines.length + 1
  while (codes.includes(`L${n}`)) n++
  config.value.lines.push({ code: `L${n}`, name: '', machines: [] })
  config.value.lines.at(-1).machines.push(blankMachine(config.value.lines.length - 1))
}

function removeLine(index: number) {
  const line = config.value.lines[index]
  const label = line.name || line.code
  if (!confirm(`Remove ${label} and its ${line.machines.length} machine(s)? Their past data stays in the database but no longer shows on the pages.`)) return
  config.value.lines.splice(index, 1)
}

function addMachine(lineIndex: number) {
  config.value.lines[lineIndex].machines.push(blankMachine(lineIndex))
}

function copyMachine(lineIndex: number, machineIndex: number) {
  // Same settings under a new code, for several identical machines
  const source = config.value.lines[lineIndex].machines[machineIndex]
  const base = source.code.replace(/\d+$/, '')
  const copy = { ...source, code: uniqueCode(base || `M${lineIndex + 1}-`, allMachineCodes()) }
  config.value.lines[lineIndex].machines.splice(machineIndex + 1, 0, copy)
}

function removeMachine(lineIndex: number, machineIndex: number) {
  const machine = config.value.lines[lineIndex].machines[machineIndex]
  if (!confirm(`Remove ${machine.code}${machine.name ? ` (${machine.name})` : ''}? Its past data stays in the database but no longer shows on the pages.`)) return
  config.value.lines[lineIndex].machines.splice(machineIndex, 1)
}
</script>

<template>
  <div class="space-y-4">
    <p class="text-sm text-ink-soft">
      {{ config.lines.length }} line(s), {{ machineCount }} machine(s). Codes must match the machine and line codes in your data files, REST calls and MQTT messages. Changing a code later separates old data from new.
    </p>

    <details class="rounded-lg border border-line bg-panel-2 p-3 text-sm">
      <summary class="cursor-pointer font-medium">Where to find each machine value</summary>
      <dl class="mt-3 grid gap-x-6 gap-y-2 md:grid-cols-2">
        <div v-for="field in MACHINE_FIELDS" :key="field.key">
          <dt class="font-medium">{{ field.label }}</dt>
          <dd class="text-xs text-ink-soft">{{ field.help }}</dd>
        </div>
      </dl>
    </details>

    <div v-for="(line, lineIndex) in config.lines" :key="lineIndex" class="rounded-xl border border-line p-4">
      <div class="mb-3 grid items-end gap-2 md:grid-cols-[8rem_1fr_auto_auto]">
        <div><label class="label">Line code</label><input v-model.trim="line.code" class="input font-medium" placeholder="L1"></div>
        <div><label class="label">Line name</label><input v-model.trim="line.name" class="input" placeholder="Injection moulding"></div>
        <button type="button" class="btn-secondary" @click="addMachine(lineIndex)">+ Add machine</button>
        <button type="button" class="btn-danger" @click="removeLine(lineIndex)">Remove line</button>
      </div>
      <div class="overflow-x-auto">
        <table class="table">
          <thead>
            <tr>
              <th>Code</th><th>Name</th>
              <th v-for="field in MACHINE_FIELDS" :key="field.key" :title="field.help" class="cursor-help whitespace-nowrap">{{ field.label }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-for="(machine, machineIndex) in line.machines" :key="machineIndex">
              <td><input v-model.trim="machine.code" class="input w-24 py-1 font-mono" placeholder="M1-01"></td>
              <td><input v-model.trim="machine.name" class="input min-w-44 py-1" placeholder="Injection moulder 250T"></td>
              <td v-for="field in MACHINE_FIELDS" :key="field.key">
                <input v-model.number="machine[field.key]" type="number" :step="field.step" min="0" class="input w-24 py-1" :class="machine[field.key] === null || machine[field.key] === '' ? 'border-warning' : ''">
              </td>
              <td class="whitespace-nowrap">
                <button type="button" class="text-xs text-accent hover:underline" @click="copyMachine(lineIndex, machineIndex)">Copy</button>
                <button type="button" class="ml-3 text-xs text-critical hover:underline disabled:opacity-40" :disabled="line.machines.length === 1" @click="removeMachine(lineIndex, machineIndex)">Remove</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <button type="button" class="btn-secondary" @click="addLine">+ Add line</button>
  </div>
</template>
