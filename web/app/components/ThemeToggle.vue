<script setup lang="ts">
const { theme, toggle } = useTheme()
</script>

<template>
  <ClientOnly>
    <button
      class="inline-flex items-center gap-1.5 rounded-lg border border-line bg-panel px-2.5 py-1.5 text-xs font-medium text-ink-soft transition-colors hover:border-accent hover:text-ink"
      :aria-label="theme === 'dark' ? 'Switch to day mode' : 'Switch to night mode'"
      @click="toggle"
    >
      <span aria-hidden="true">{{ theme === 'dark' ? '☀' : '☾' }}</span>{{ theme === 'dark' ? 'Day' : 'Night' }}
    </button>
  </ClientOnly>
</template>
