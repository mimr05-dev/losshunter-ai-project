<script setup lang="ts">
definePageMeta({ roles: ['manager', 'admin'] })
const { data } = await useFetch<{ items: any[] }>('/api/admin/quarantine')
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-2xl font-semibold tracking-tight">Safety screen</h1>
      <p class="text-sm text-ink-soft">Shift notes that looked like instructions to the AI. They stay visible to people but are never sent to the AI.</p>
    </div>
    <ShiftKey />
    <div class="card p-0">
      <table class="table">
        <thead><tr><th>Date · shift</th><th>Line</th><th>Written by</th><th>Note</th><th>Why it was held</th></tr></thead>
        <tbody>
          <tr v-for="note in data?.items" :key="note.id">
            <td class="whitespace-nowrap">{{ note.date }} <ShiftLabel :code="note.shift" /></td>
            <td>{{ note.line }} {{ note.machine ?? '' }}</td>
            <td class="whitespace-nowrap"><p>{{ note.author }}</p><p class="text-xs text-ink-soft">{{ note.position || 'Position not given' }}</p></td>
            <td class="max-w-md">{{ note.text }}</td>
            <td class="text-xs">{{ note.reasons.join('; ') }}</td>
          </tr>
          <tr v-if="!data?.items.length"><td colspan="5" class="py-6 text-center text-ink-soft">Nothing held back.</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
