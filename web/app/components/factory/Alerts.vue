<script setup lang="ts">
const config = defineModel<any>({ required: true })

const FIELDS = [
  { key: 'long_stop_minutes', label: 'Stop longer than (minutes)', help: 'One stop this long sends an urgent alert.' },
  { key: 'shift_loss_rm', label: 'Shift loss above (RM)', help: 'One machine losing this much in a shift sends an urgent alert.' },
  { key: 'baseline_multiplier', label: 'Times the normal level', help: 'Urgent when a loss is this many times the machine\'s usual loss.', step: 0.5 },
  { key: 'baseline_days', label: 'Normal level from the last (days)', help: 'How many days of history set each machine\'s usual loss.' },
  { key: 'baseline_min_rm', label: 'Ignore jumps under (RM)', help: 'A jump above normal must also be at least this much to be urgent.' },
  { key: 'min_loss_rm', label: 'Ignore losses under (RM)', help: 'Smaller losses are not recorded, to keep the list useful.' },
  { key: 'analyse_min_rm', label: 'AI explains losses above (RM)', help: 'Smaller losses show figures only, which saves AI cost.' },
  { key: 'analyse_min_idle_rm', label: 'AI explains idle energy above (RM)', help: 'Same, for energy used while not producing.' },
]
</script>

<template>
  <div class="grid gap-4 md:grid-cols-3">
    <div v-for="field in FIELDS" :key="field.key">
      <label class="label" :for="field.key">{{ field.label }}</label>
      <input :id="field.key" v-model.number="config.alerts[field.key]" type="number" :step="field.step ?? 1" min="0" class="input">
      <p class="mt-1 text-[11px] text-ink-soft">{{ field.help }}</p>
    </div>
    <div>
      <label class="label" for="rule">Suggest a rule after (identical corrections)</label>
      <input id="rule" v-model.number="config.learning.rule_suggestion_threshold" type="number" min="2" class="input">
      <p class="mt-1 text-[11px] text-ink-soft">When supervisors correct the AI the same way this many times, a rule is suggested for an admin to approve.</p>
    </div>
  </div>
</template>
