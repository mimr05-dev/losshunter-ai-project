<script setup lang="ts">
const { can } = useUser()
const status = ref('pending')
const line = ref('')
const query = computed(() => ({ status: status.value, line: line.value || undefined, page_size: 50 }))
const { data, error, refresh } = await useFetch<{ total: number, pending: number, items: any[] }>('/api/notes', { query })

const busy = ref<number | null>(null)
const rejecting = ref<number | null>(null)
const reason = ref('')
const failure = ref('')

async function review(id: number, action: 'approve' | 'reject') {
  // Sends the supervisor's review; approved notes become evidence the AI can read
  busy.value = id
  failure.value = ''
  try {
    await $fetch(`/api/notes/${id}/review`, { method: 'POST', body: { action, reason: action === 'reject' ? reason.value : '' } })
    rejecting.value = null
    reason.value = ''
    await refresh()
  }
  catch (err) {
    failure.value = errorMessage(err)
  }
  finally {
    busy.value = null
  }
}

function startReject(id: number) {
  rejecting.value = id
  reason.value = ''
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="text-2xl font-semibold tracking-tight">Shift notes</h1>
        <p class="text-sm text-ink-soft">
          Notes written on the floor reach the AI only after the line's supervisor approves them.
          <span v-if="data" class="font-medium text-ink">{{ data.pending }} waiting for review.</span>
        </p>
      </div>
      <div class="flex flex-wrap items-end gap-2">
        <div>
          <label class="label" for="status">Status</label>
          <select id="status" v-model="status" class="input">
            <option value="pending">Waiting for review</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="all">All</option>
          </select>
        </div>
        <div><label class="label" for="line">Line</label><input id="line" v-model.trim="line" class="input" placeholder="L2"></div>
      </div>
    </div>

    <p v-if="error" class="card text-critical">{{ errorMessage(error) }}</p>
    <p v-if="failure" class="card text-sm text-critical">{{ failure }}</p>

    <ShiftKey />
    <div class="card overflow-x-auto p-0">
      <table class="table">
        <thead><tr><th>Date · shift</th><th>Line</th><th>Written by</th><th>Note</th><th>Review</th></tr></thead>
        <tbody>
          <tr v-for="note in data?.items" :key="note.id">
            <td class="whitespace-nowrap">{{ note.date }} <ShiftLabel :code="note.shift" /></td>
            <td class="whitespace-nowrap">{{ note.line }}<span v-if="note.machine" class="ml-1.5 text-xs text-ink-soft">{{ note.machine }}</span></td>
            <td class="whitespace-nowrap">
              <p class="font-medium">{{ note.author }}</p>
              <p class="text-xs text-ink-soft">{{ note.position || 'Position not given' }}</p>
            </td>
            <td class="min-w-72">
              <p>{{ note.text }}</p>
              <p v-if="note.screen_status !== 'clean'" class="mt-1 text-xs text-critical">▲ Held by the safety screen: {{ note.screen_reasons.join(', ') }}</p>
            </td>
            <td class="min-w-56">
              <template v-if="note.review_status === 'pending'">
                <div v-if="can('supervisor', 'manager') && rejecting !== note.id" class="flex flex-wrap gap-2">
                  <button v-if="note.screen_status === 'clean'" class="btn-primary" :disabled="busy === note.id" @click="review(note.id, 'approve')">Approve</button>
                  <button class="btn-secondary" :disabled="busy === note.id" @click="startReject(note.id)">Reject</button>
                </div>
                <form v-else-if="rejecting === note.id" class="space-y-2" @submit.prevent="review(note.id, 'reject')">
                  <input v-model="reason" class="input" maxlength="300" placeholder="Why it is rejected" required>
                  <div class="flex gap-2">
                    <button class="btn-danger" :disabled="busy === note.id || reason.trim().length < 3">Reject note</button>
                    <button type="button" class="btn-secondary" @click="rejecting = null">Cancel</button>
                  </div>
                </form>
                <StatusBadge v-else kind="note" value="pending" />
              </template>
              <template v-else>
                <StatusBadge kind="note" :value="note.review_status" />
                <p v-if="note.reviewed_by" class="mt-1 text-xs text-ink-soft">{{ note.reviewed_by }}, {{ note.reviewed_at?.replace('T', ' ').slice(0, 16) }}</p>
                <p v-else class="mt-1 text-xs text-ink-soft">Simulated history</p>
                <p v-if="note.review_note" class="mt-1 text-xs">{{ note.review_note }}</p>
              </template>
            </td>
          </tr>
          <tr v-if="!data?.items.length"><td colspan="5" class="py-6 text-center text-ink-soft">No notes here.</td></tr>
        </tbody>
      </table>
    </div>
    <p v-if="data" class="text-sm text-ink-soft">Showing {{ data.items.length }} of {{ data.total }} notes</p>
  </div>
</template>
