<script setup lang="ts">
definePageMeta({ layout: 'auth' })

const route = useRoute()
const { refresh } = useUser()
const firstRun = useFirstRun()
const form = reactive({
  setup_code: typeof route.query.code === 'string' ? route.query.code : '',
  full_name: '',
  email: '',
  password: '',
  openai_api_key: '',
})
const error = ref('')
const busy = ref(false)

async function submit() {
  // Creates the first admin, logs them in and opens the factory setup wizard
  error.value = ''
  busy.value = true
  try {
    await $fetch('/api/setup/first-admin', { method: 'POST', body: form })
    await $fetch('/api/auth/login', { method: 'POST', body: { email: form.email, password: form.password } })
    firstRun.needsAdmin.value = false
    await refresh()
    await navigateTo('/setup')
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
    <div>
      <h1 class="text-lg font-semibold">Welcome to LossHunter AI</h1>
      <p class="mt-1 text-sm text-ink-soft">Create the admin account for this factory. After this you set up your lines and machines.</p>
    </div>
    <div>
      <label class="label" for="code">Setup code</label>
      <input id="code" v-model="form.setup_code" class="input font-mono uppercase tracking-widest" maxlength="32" autocomplete="off" required>
      <p class="mt-1 text-xs text-ink-soft">Shown in the LossHunter AI window on the PC where it is installed.</p>
    </div>
    <div>
      <label class="label" for="name">Full name</label>
      <input id="name" v-model="form.full_name" class="input" maxlength="120" required>
    </div>
    <div>
      <label class="label" for="email">Work email</label>
      <input id="email" v-model="form.email" class="input" type="email" autocomplete="username" required>
    </div>
    <div>
      <label class="label" for="password">Password</label>
      <input id="password" v-model="form.password" class="input" type="password" autocomplete="new-password" minlength="10" required>
      <p class="mt-1 text-xs text-ink-soft">At least 10 characters, with letters and numbers.</p>
    </div>
    <div>
      <label class="label" for="key">OpenAI API key</label>
      <input id="key" v-model="form.openai_api_key" class="input font-mono" type="password" autocomplete="off" placeholder="sk-...">
      <p class="mt-1 text-xs text-ink-soft">
        Used to explain causes and answer chatbot questions, charged to your OpenAI account. Leave it empty to use
        figures, the dashboard and reports only; add it later in the .env file shown in the LossHunter AI window.
      </p>
    </div>
    <p v-if="error" class="rounded-lg bg-critical/10 px-3 py-2 text-sm text-critical">{{ error }}</p>
    <button class="btn-primary w-full" :disabled="busy">{{ busy ? 'Creating...' : 'Create admin and continue' }}</button>
  </form>
</template>
