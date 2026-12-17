<script setup lang="ts">
const config = defineModel<any>({ required: true })
const rows = ref<{ code: string, description: string }[]>(
  Object.entries(config.value.alarm_codes ?? {}).map(([code, description]) => ({ code, description: String(description) })),
)

watch(rows, (value) => {
  // Keeps alarm_codes in step with the table, skipping rows without a code
  config.value.alarm_codes = Object.fromEntries(value.filter(r => r.code.trim()).map(r => [r.code.trim(), r.description.trim()]))
}, { deep: true })

function addRow() {
  rows.value.push({ code: '', description: '' })
}
</script>

<template>
  <div class="space-y-3">
    <p class="text-[11px] text-ink-soft">
      The stop reasons and alarm codes your machines or operators use, exactly as they appear in your data (for example H-21). The AI reads the description to understand each code. Machine events with a code that is not listed here are rejected when they arrive, so list every code your machines send.
    </p>
    <div v-for="(row, index) in rows" :key="index" class="grid grid-cols-[10rem_1fr_auto] gap-2">
      <input v-model="row.code" class="input font-mono" placeholder="H-21" maxlength="32">
      <input v-model="row.description" class="input" placeholder="Barrel heater zone temperature deviation">
      <button type="button" class="btn-secondary" @click="rows.splice(index, 1)">Remove</button>
    </div>
    <p v-if="!rows.length" class="text-sm text-ink-soft">No alarm codes yet.</p>
    <button type="button" class="btn-secondary" @click="addRow">+ Add alarm code</button>
  </div>
</template>
