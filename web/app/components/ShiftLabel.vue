<script setup lang="ts">
defineProps<{ code: string | null | undefined }>()
const { describe } = useShifts()
</script>

<template>
  <span class="cursor-help text-xs text-ink-soft underline decoration-dotted underline-offset-2" :title="describe(code)">{{ code ?? 'day' }}</span>
</template>
