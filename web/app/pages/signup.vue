<script setup lang="ts">
definePageMeta({ layout: 'auth' })

const form = reactive({ email: '', full_name: '', password: '' })
const error = ref('')
const message = ref('')
const busy = ref(false)

async function submit() {
  // Creates a supervisor account; the backend emails a verification link
  error.value = ''
  busy.value = true
  try {
    const result = await $fetch<{ message: string }>('/api/auth/signup', { method: 'POST', body: form })
    message.value = result.message
  }
  catch (err) {
    error.value = errorMessage(err)
  }
  finally {
    busy.value = false
  }
}

async function resend() {
  const result = await $fetch<{ message: string }>('/api/auth/resend', { method: 'POST', body: { email: form.email } })
  message.value = result.message
}
</script>

<template>
  <div v-if="message" class="space-y-3">
    <h1 class="text-lg font-semibold">Check your email</h1>
    <p class="text-sm">{{ message }}</p>
    <p class="text-sm text-ink-soft">After verifying, ask an admin to assign your production lines.</p>
    <button class="btn-secondary" @click="resend">Send the link again</button>
  </div>
  <form v-else class="space-y-4" @submit.prevent="submit">
    <h1 class="text-lg font-semibold">Create a supervisor account</h1>
    <div>
      <label class="label" for="name">Full name</label>
      <input id="name" v-model="form.full_name" class="input" maxlength="120" required>
    </div>
    <div>
      <label class="label" for="email">Work email</label>
      <input id="email" v-model="form.email" class="input" type="email" autocomplete="email" required>
    </div>
    <div>
      <label class="label" for="password">Password</label>
      <input id="password" v-model="form.password" class="input" type="password" autocomplete="new-password" minlength="10" required>
      <p class="mt-1 text-xs text-ink-soft">At least 10 characters, with letters and numbers.</p>
    </div>
    <p v-if="error" class="rounded-lg bg-critical/10 px-3 py-2 text-sm text-critical">{{ error }}</p>
    <button class="btn-primary w-full" :disabled="busy">{{ busy ? 'Creating...' : 'Sign up' }}</button>
    <p class="text-sm text-ink-soft">Have an account? <NuxtLink to="/login" class="text-ink underline">Log in</NuxtLink></p>
  </form>
</template>
