<script setup lang="ts">
const config = defineModel<any>({ required: true })
const WEEKDAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
</script>

<template>
  <div class="space-y-3">
    <p class="text-[11px] text-ink-soft">Copy these from your electricity bill or your supplier's tariff sheet. They turn kWh into ringgit for idle energy and the bill comparison.</p>
    <div class="grid gap-4 md:grid-cols-3">
      <div><label class="label" for="peak">Peak rate (RM per kWh)</label><input id="peak" v-model.number="config.tariff.peak_rate_rm_per_kwh" type="number" step="0.001" min="0" class="input"></div>
      <div><label class="label" for="offpeak">Off-peak rate (RM per kWh)</label><input id="offpeak" v-model.number="config.tariff.off_peak_rate_rm_per_kwh" type="number" step="0.001" min="0" class="input"></div>
      <div><label class="label" for="md">Maximum demand charge (RM per kW)</label><input id="md" v-model.number="config.tariff.max_demand_rm_per_kw" type="number" step="0.1" min="0" class="input"></div>
      <div><label class="label" for="pstart">Peak period starts</label><input id="pstart" v-model="config.tariff.peak_start" type="time" class="input"></div>
      <div><label class="label" for="pend">Peak period ends</label><input id="pend" v-model="config.tariff.peak_end" type="time" class="input"></div>
      <div>
        <label class="label">Peak rate applies on</label>
        <div class="flex flex-wrap gap-3 pt-1 text-sm">
          <label v-for="day in WEEKDAYS" :key="day" class="flex items-center gap-1">
            <input v-model="config.tariff.peak_days" type="checkbox" :value="day">{{ day }}
          </label>
        </div>
      </div>
    </div>
  </div>
</template>
