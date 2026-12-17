<script setup lang="ts">
definePageMeta({ roles: ['admin'] })

const { data, refresh } = await useFetch<{ items: any[] }>('/api/admin/users')
const form = reactive({ email: '', full_name: '', password: '', role: 'supervisor', lines: '' })
const failure = ref('')
const message = ref('')

function parseLines(text: string) {
  return text.split(',').map(code => code.trim()).filter(Boolean)
}

async function update(user: any, changes: Record<string, unknown>) {
  // Changes one user's role, lines or active flag
  failure.value = ''
  try {
    await $fetch(`/api/admin/users/${user.id}`, { method: 'PATCH', body: changes })
    await refresh()
  }
  catch (err) {
    failure.value = errorMessage(err)
  }
}

async function create() {
  failure.value = ''
  message.value = ''
  try {
    await $fetch('/api/admin/users', { method: 'POST', body: { ...form, lines: parseLines(form.lines) } })
    message.value = `Created ${form.email}`
    Object.assign(form, { email: '', full_name: '', password: '', role: 'supervisor', lines: '' })
    await refresh()
  }
  catch (err) {
    failure.value = errorMessage(err)
  }
}
</script>

<template>
  <div class="space-y-5">
    <h1 class="text-2xl font-semibold tracking-tight">Users</h1>
    <p v-if="failure" class="card text-sm text-critical">{{ failure }}</p>
    <div class="card overflow-x-auto p-0">
      <table class="table">
        <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Lines</th><th>Verified</th><th>Active</th><th>Last login</th></tr></thead>
        <tbody>
          <tr v-for="user in data?.items" :key="user.id">
            <td>{{ user.full_name }}</td>
            <td class="text-xs">{{ user.email }}</td>
            <td>
              <select :value="user.role" class="input py-1" @change="update(user, { role: ($event.target as HTMLSelectElement).value })">
                <option value="supervisor">supervisor</option><option value="manager">manager</option><option value="admin">admin</option>
              </select>
            </td>
            <td>
              <input :value="user.lines.join(', ')" class="input py-1" placeholder="L1, L2" @change="update(user, { lines: parseLines(($event.target as HTMLInputElement).value) })">
            </td>
            <td>{{ user.is_verified ? 'yes' : 'no' }}</td>
            <td><input type="checkbox" :checked="user.is_active" @change="update(user, { is_active: ($event.target as HTMLInputElement).checked })"></td>
            <td class="text-xs">{{ user.last_login?.slice(0, 16).replace('T', ' ') ?? '-' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <form class="card grid gap-3 md:grid-cols-6" @submit.prevent="create">
      <h2 class="font-semibold md:col-span-6">Add a user</h2>
      <input v-model="form.full_name" class="input" placeholder="Full name" required>
      <input v-model="form.email" class="input" type="email" placeholder="Email" required>
      <input v-model="form.password" class="input" type="password" placeholder="Temporary password" required>
      <select v-model="form.role" class="input"><option>supervisor</option><option>manager</option><option>admin</option></select>
      <input v-model="form.lines" class="input" placeholder="Lines, e.g. L1, L2">
      <button class="btn-primary">Create</button>
      <p v-if="message" class="text-sm text-good md:col-span-6">{{ message }}</p>
    </form>
  </div>
</template>
