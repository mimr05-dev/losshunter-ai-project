<script setup lang="ts">
definePageMeta({ roles: ['admin'] })

const page = ref(1)
const action = ref('')
const query = computed(() => ({ page: page.value, page_size: 50, action: action.value || undefined }))
const { data } = await useFetch<{ total: number, items: any[] }>('/api/admin/audit', { query })
watch(action, () => { page.value = 1 })
</script>

<template>
  <div class="space-y-4">
    <h1 class="text-2xl font-semibold tracking-tight">Audit log</h1>
    <div class="flex items-end gap-3">
      <div>
        <label class="label">Action starts with</label>
        <input v-model.trim="action" class="input" placeholder="auth., loss., rule., factory.">
      </div>
      <p class="text-sm text-ink-soft">{{ num(data?.total) }} entries</p>
    </div>
    <div class="card overflow-x-auto p-0">
      <table class="table">
        <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Target</th><th>IP</th><th>Detail</th></tr></thead>
        <tbody>
          <tr v-for="row in data?.items" :key="row.id">
            <td class="whitespace-nowrap text-xs">{{ row.at.replace('T', ' ').slice(0, 19) }}</td>
            <td class="text-xs">{{ row.email ?? '-' }}</td>
            <td class="font-mono text-xs">{{ row.action }}</td>
            <td class="text-xs">{{ row.target ?? '-' }}</td>
            <td class="text-xs">{{ row.ip ?? '-' }}</td>
            <td class="max-w-sm truncate font-mono text-xs" :title="JSON.stringify(row.detail)">{{ JSON.stringify(row.detail) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="flex gap-2">
      <button class="btn-secondary" :disabled="page <= 1" @click="page--">Previous</button>
      <button class="btn-secondary" :disabled="page * 50 >= (data?.total ?? 0)" @click="page++">Next</button>
    </div>
  </div>
</template>
