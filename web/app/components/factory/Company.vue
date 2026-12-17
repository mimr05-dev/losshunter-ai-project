<script setup lang="ts">
const config = defineModel<any>({ required: true })
const WEEKDAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']

function addShift() {
  // New shift starts where the last one ends
  const last = config.value.shifts.at(-1)
  const codes = config.value.shifts.map((s: any) => s.code)
  const code = 'ABCDEFGH'.split('').find(letter => !codes.includes(letter)) ?? `S${codes.length + 1}`
  config.value.shifts.push({ code, start: last?.end ?? '07:00', end: '', break_minutes: 30 })
}

function removeShift(index: number) {
  config.value.shifts.splice(index, 1)
}
</script>

<template>
  <div class="grid gap-4 md:grid-cols-3">
    <div>
      <label class="label" for="company">Company name</label>
      <input id="company" v-model.trim="config.company.name" class="input" placeholder="Your company Sdn Bhd">
    </div>
    <div>
      <label class="label" for="timezone">Time zone</label>
      <input id="timezone" v-model.trim="config.company.timezone" class="input" placeholder="Asia/Kuala_Lumpur">
      <p class="mt-1 text-[11px] text-ink-soft">Used for shift times and report dates.</p>
    </div>
    <div>
      <label class="label">Working days</label>
      <div class="flex flex-wrap gap-3 pt-1 text-sm">
        <label v-for="day in WEEKDAYS" :key="day" class="flex items-center gap-1">
          <input v-model="config.working_days" type="checkbox" :value="day">{{ day }}
        </label>
      </div>
      <p class="mt-1 text-[11px] text-ink-soft">Energy used on other days counts as idle energy.</p>
    </div>

    <div class="md:col-span-3">
      <p class="label">Shifts</p>
      <p class="mb-2 text-[11px] text-ink-soft">Each shift's code appears on every loss (for example A, B, C). A shift that ends before it starts runs past midnight.</p>
      <div v-for="(shift, index) in config.shifts" :key="index" class="mb-2 grid grid-cols-[1fr_1fr_1fr_1fr_auto] items-end gap-2">
        <div><label class="label">Code</label><input v-model.trim="shift.code" class="input" maxlength="8"></div>
        <div><label class="label">Start</label><input v-model="shift.start" type="time" class="input"></div>
        <div><label class="label">End</label><input v-model="shift.end" type="time" class="input"></div>
        <div><label class="label">Break minutes</label><input v-model.number="shift.break_minutes" type="number" min="0" class="input"></div>
        <button type="button" class="btn-secondary" :disabled="config.shifts.length === 1" @click="removeShift(index)">Remove</button>
      </div>
      <button type="button" class="btn-secondary" @click="addShift">+ Add shift</button>
    </div>
  </div>
</template>
