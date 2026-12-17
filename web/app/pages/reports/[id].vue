<script setup lang="ts">
const route = useRoute()
const { can } = useUser()
const { data, error, refresh } = await useFetch<any>(`/api/reports/${route.params.id}`)
const sending = ref(false)
const result = ref('')

async function send() {
  sending.value = true
  try {
    const response = await $fetch<{ channels: Record<string, { status: string }> }>(`/api/reports/${route.params.id}/send`, { method: 'POST' })
    result.value = Object.entries(response.channels).map(([channel, value]) => `${channel}: ${value.status}`).join(' · ')
    await refresh()
  }
  catch (err) {
    result.value = errorMessage(err)
  }
  finally {
    sending.value = false
  }
}
</script>

<template>
  <div class="space-y-4">
    <NuxtLink to="/reports" class="text-sm text-ink-soft hover:text-ink">← All reports</NuxtLink>
    <p v-if="error" class="card text-critical">{{ errorMessage(error) }}</p>
    <template v-if="data">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <h1 class="text-2xl font-semibold tracking-tight">{{ data.kind === 'monthly' ? 'Monthly loss report' : 'Weekly summary' }}: {{ data.period_start }} to {{ data.period_end }}</h1>
        <div v-if="can('manager', 'admin')" class="flex items-center gap-3">
          <span class="text-xs text-ink-soft">{{ result }}</span>
          <button class="btn-primary" :disabled="sending" @click="send">Send by email and Telegram</button>
        </div>
      </div>
      <div class="card">
        <pre class="overflow-x-auto whitespace-pre-wrap font-mono text-sm leading-relaxed">{{ data.text }}</pre>
      </div>
      <div class="card">
        <h2 class="mb-3 font-semibold">Top losses: decide on each</h2>
        <ul class="divide-y divide-line">
          <li v-for="item in data.content.top_losses" :key="`${item.code}-${item.loss_type}-${item.reason_code}`" class="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
            <span><b>{{ rm(item.rm) }}</b> · {{ LOSS_LABELS[item.loss_type] }} · {{ item.scope === 'machine' ? 'Machine' : 'Line' }} {{ item.code }} {{ item.reason_code ? `· ${item.reason_code}` : '' }}</span>
            <NuxtLink :to="`/losses/${item.loss_ids[0]}`" class="btn-secondary">Open biggest loss</NuxtLink>
          </li>
        </ul>
      </div>
    </template>
  </div>
</template>
