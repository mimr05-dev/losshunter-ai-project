<script setup lang="ts">
const props = defineProps<{ kind: 'severity' | 'status' | 'analysis' | 'note', value: string | null }>()

const styles: Record<string, { icon: string, label: string, cls: string, title?: string }> = {
  'severity:urgent': { icon: '▲', label: 'Urgent', cls: 'bg-critical/10 text-critical border-critical/40 pulse-urgent' },
  'severity:abnormal': { icon: '●', label: 'Above baseline', cls: 'bg-warning/10 text-warning border-warning/40' },
  'severity:normal': { icon: '○', label: 'Normal', cls: 'bg-panel text-ink-soft border-line' },
  'status:open': { icon: '○', label: 'Open', cls: 'bg-panel text-ink-soft border-line' },
  'status:approved': { icon: '✓', label: 'Approved', cls: 'bg-good/10 text-good border-good/40' },
  'status:dismissed': { icon: '–', label: 'Dismissed', cls: 'bg-paper text-ink-soft border-line' },
  'status:corrected': { icon: '↺', label: 'Corrected', cls: 'bg-info/10 text-info border-info/40' },
  'status:resolved': { icon: '✔', label: 'Resolved', cls: 'bg-good/20 text-good border-good/60' },
  'status:waiting_fix': { icon: '⚒', label: 'Waiting for fix', cls: 'bg-warning/10 text-warning border-warning/40' },
  'note:pending': { icon: '…', label: 'Waiting for review', cls: 'bg-warning/10 text-warning border-warning/40' },
  'note:approved': { icon: '✓', label: 'Approved for AI', cls: 'bg-good/10 text-good border-good/40' },
  'note:rejected': { icon: '✕', label: 'Rejected', cls: 'bg-paper text-ink-soft border-line' },
  'analysis:ai': { icon: '◆', label: 'AI cause', cls: 'bg-panel text-ink border-line' },
  'analysis:rule': { icon: '■', label: 'Approved rule', cls: 'bg-panel text-ink border-line' },
  'analysis:figures_only': { icon: '#', label: 'Figures only', cls: 'bg-paper text-ink-soft border-line', title: 'The AI could not give a checked cause (no model, or its answer failed the checks). The figures are still exact.' },
  'analysis:pending': { icon: '…', label: 'Waiting for AI', cls: 'bg-paper text-ink-soft border-line', title: 'The cause finder has not run on this loss yet. It runs every 5 minutes in the worker, or with the analyse command.' },
  'analysis:skipped': { icon: '·', label: 'Routine', cls: 'bg-paper text-ink-soft border-line', title: 'A normal-level loss that is not sent to the AI one by one. Slow running and scrap are summed per line in the report; downtime and idle energy below the limits in Factory settings stay figures only.' },
}

const style = computed(() => styles[`${props.kind}:${props.value}`] ?? { icon: '·', label: props.value ?? '-', cls: 'bg-panel text-ink-soft border-line', title: undefined })
</script>

<template>
  <span class="inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium" :class="[style.cls, style.title ? 'cursor-help' : '']" :title="style.title">
    <span aria-hidden="true">{{ style.icon }}</span>{{ style.label }}
  </span>
</template>
