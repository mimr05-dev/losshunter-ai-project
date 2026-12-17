<script setup lang="ts">
definePageMeta({ layout: 'auth' })

const route = useRoute()
const { refresh } = useUser()
const email = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)

async function submit() {
  // Logs in through the Nuxt server, which keeps the session in an httpOnly cookie
  error.value = ''
  busy.value = true
  try {
    await $fetch('/api/auth/login', { method: 'POST', body: { email: email.value, password: password.value } })
    await refresh()
    const next = typeof route.query.next === 'string' && route.query.next.startsWith('/') && !route.query.next.startsWith('//') ? route.query.next : '/'
    await navigateTo(next)
  }
  catch (err) {
    error.value = errorMessage(err)
  }
  finally {
    busy.value = false
  }
}
</script>

<template>
  <form class="space-y-4" @submit.prevent="submit">
    <h1 class="text-lg font-semibold">Log in</h1>
    <div>
      <label class="label" for="email">Email</label>
      <input id="email" v-model="email" class="input" type="email" autocomplete="username" required>
    </div>
    <div>
      <label class="label" for="password">Password</label>
      <input id="password" v-model="password" class="input" type="password" autocomplete="current-password" required>
    </div>
    <p v-if="error" class="rounded-lg bg-critical/10 px-3 py-2 text-sm text-critical">{{ error }}</p>
    <button class="btn-primary w-full" :disabled="busy">{{ busy ? 'Logging in...' : 'Log in' }}</button>
    <p class="text-sm text-ink-soft">No account? <NuxtLink to="/signup" class="text-ink underline">Sign up</NuxtLink></p>
  </form>
</template>
