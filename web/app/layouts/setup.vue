<script setup lang="ts">
const { user, logout } = useUser()
</script>

<template>
  <div class="min-h-screen">
    <header class="flex items-center justify-between border-b border-line bg-panel px-6 py-4">
      <div class="flex items-center gap-2">
        <span class="inline-block h-3 w-3 rounded-sm bg-accent shadow-[0_0_10px_var(--accent-glow)]" />
        <span class="font-display text-lg font-semibold tracking-tight">LossHunter<span class="text-accent"> AI</span></span>
        <span class="ml-2 text-sm text-ink-soft">Setup</span>
      </div>
      <div class="flex items-center gap-3 text-sm">
        <span v-if="user" class="text-ink-soft">{{ user.full_name }} · {{ user.role }}</span>
        <ThemeToggle />
        <button class="text-xs text-ink-soft underline hover:text-ink" @click="logout">Log out</button>
      </div>
    </header>
    <main class="mx-auto max-w-6xl px-6 py-8">
      <slot />
    </main>
  </div>
</template>
