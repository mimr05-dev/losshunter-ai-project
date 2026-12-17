<script setup lang="ts">
const config = defineModel<any>({ required: true })
</script>

<template>
  <div class="grid gap-4 md:grid-cols-3">
    <label class="flex items-center gap-2 text-sm"><input v-model="config.reports.monthly.enabled" type="checkbox"> Monthly loss report on day {{ config.reports.monthly.day_of_month }} at {{ config.reports.monthly.hour }}:00</label>
    <label class="flex items-center gap-2 text-sm"><input v-model="config.reports.weekly.enabled" type="checkbox"> Weekly summary every {{ config.reports.weekly.weekday }}</label>
    <label class="flex items-center gap-2 text-sm"><input v-model="config.reports.telegram" type="checkbox"> Also post reports to Telegram</label>
    <div>
      <label class="label" for="target">OEE target</label>
      <input id="target" v-model.number="config.reports.oee_target" type="number" step="0.01" min="0" max="1" class="input">
      <p class="mt-1 text-[11px] text-ink-soft">As a fraction: 0.85 means 85%.</p>
    </div>
    <div><label class="label" for="top">Top losses in each report</label><input id="top" v-model.number="config.reports.top_losses" type="number" min="1" class="input"></div>
    <div>
      <label class="label" for="recipients">Email recipients (comma separated)</label>
      <input id="recipients" :value="config.reports.email_recipients.join(', ')" class="input" @change="config.reports.email_recipients = ($event.target as HTMLInputElement).value.split(',').map((s: string) => s.trim()).filter(Boolean)">
    </div>
  </div>
</template>
