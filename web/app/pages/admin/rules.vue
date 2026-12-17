<script setup lang="ts">
definePageMeta({ roles: ['manager', 'admin'] })

const { can } = useUser()
const { data, refresh } = await useFetch<{ items: any[] }>('/api/admin/rules')
const failure = ref('')

async function act(id: number, action: 'approve' | 'reject' | 'rollback') {
  // Admin decision on a rule suggested after repeated identical corrections
  failure.value = ''
  try {
    await $fetch(`/api/admin/rules/${id}/${action}`, { method: 'POST', body: {} })
    await refresh()
  }
  catch (err) {
    failure.value = errorMessage(err)
  }
}
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-2xl font-semibold tracking-tight">Learning rules</h1>
      <p class="text-sm text-ink-soft">When supervisors make the same correction 3 times, LossHunter suggests a fixed rule. Once an admin approves it, code handles that case directly instead of the AI. Rules are versioned and can be rolled back.</p>
    </div>
    <p v-if="failure" class="card text-sm text-critical">{{ failure }}</p>
    <div v-for="rule in data?.items" :key="rule.id" class="card space-y-2">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <p class="font-medium">{{ rule.machine }} · {{ rule.reason_code ?? rule.loss_type }} → {{ rule.cause_code }} <span class="text-xs text-ink-soft">v{{ rule.version }} · {{ rule.status }}</span></p>
        <div v-if="can('admin')" class="flex gap-2">
          <template v-if="rule.status === 'pending'">
            <button class="btn-primary" @click="act(rule.id, 'approve')">Approve</button>
            <button class="btn-secondary" @click="act(rule.id, 'reject')">Reject</button>
          </template>
          <button v-if="rule.status === 'active'" class="btn-danger" @click="act(rule.id, 'rollback')">Roll back</button>
        </div>
      </div>
      <p class="text-sm">{{ rule.suggested_action }}</p>
      <details class="text-xs text-ink-soft">
        <summary class="cursor-pointer">Based on {{ rule.corrections.length }} corrections</summary>
        <ul class="mt-1 space-y-1">
          <li v-for="c in rule.corrections" :key="c.id">AI said {{ c.ai_cause ?? 'none' }}: "{{ c.reason }}" ({{ c.at.slice(0, 10) }})</li>
        </ul>
      </details>
    </div>
    <p v-if="!data?.items.length" class="card text-sm text-ink-soft">No rule suggestions yet.</p>
  </div>
</template>
