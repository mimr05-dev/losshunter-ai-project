<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'

defineProps<{
  label: string
  value: string
  hint?: string
  tone?: 'default' | 'good' | 'warning' | 'critical'
  to?: RouteLocationRaw
}>()

const NuxtLink = resolveComponent('NuxtLink')
</script>

<template>
  <component
    :is="to ? NuxtLink : 'div'"
    :to="to"
    class="card relative block h-full overflow-hidden"
    :class="to ? 'transition-all hover:border-accent hover:bg-panel-2 hover:shadow-[0_0_18px_-6px_var(--accent-glow)]' : ''"
  >
    <span
      class="absolute inset-x-0 top-0 h-0.5"
      :class="{
        'bg-accent/70': !tone || tone === 'default',
        'bg-good': tone === 'good',
        'bg-warning': tone === 'warning',
        'bg-critical': tone === 'critical',
      }"
      aria-hidden="true"
    />
    <p class="flex items-center justify-between text-xs font-medium uppercase tracking-wide text-ink-soft">
      {{ label }}<span v-if="to" aria-hidden="true">→</span>
    </p>
    <p class="num mt-2 text-[1.7rem] font-semibold tracking-tight">{{ value }}</p>
    <p
      v-if="hint"
      class="mt-1 text-xs"
      :class="{
        'text-ink-soft': !tone || tone === 'default',
        'text-good': tone === 'good',
        'text-warning': tone === 'warning',
        'text-critical': tone === 'critical',
      }"
    >
      {{ hint }}
    </p>
  </component>
</template>
