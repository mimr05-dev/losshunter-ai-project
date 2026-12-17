<script setup lang="ts">
definePageMeta({ layout: 'auth' })

const route = useRoute()
const state = ref<'checking' | 'ok' | 'failed'>('checking')
const message = ref('')

onMounted(async () => {
  // Sends the token from the email link to the backend
  const token = typeof route.query.token === 'string' ? route.query.token : ''
  try {
    const result = await $fetch<{ message: string }>('/api/auth/verify', { method: 'POST', body: { token } })
    message.value = result.message
    state.value = 'ok'
  }
  catch (err) {
    message.value = errorMessage(err)
    state.value = 'failed'
  }
})
</script>

<template>
  <div class="space-y-3">
    <h1 class="text-lg font-semibold">Email verification</h1>
    <p v-if="state === 'checking'" class="text-sm text-ink-soft">Checking your link...</p>
    <p v-else class="text-sm" :class="state === 'ok' ? 'text-good' : 'text-critical'">{{ message }}</p>
    <NuxtLink v-if="state !== 'checking'" to="/login" class="btn-primary">Go to log in</NuxtLink>
  </div>
</template>
