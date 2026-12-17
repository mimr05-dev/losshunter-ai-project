<script setup lang="ts">
interface DailyLoss {
  date: string
  downtime: number
  slow_running: number
  scrap: number
  idle_energy: number
}

const props = defineProps<{ daily: DailyLoss[] }>()
const emit = defineEmits<{ select: [date: string, lossType: string | null] }>()

// Fixed series order and slots: colour follows the loss type, never its rank
const SERIES = [
  { key: 'downtime', label: 'Downtime', color: 'var(--color-series-1)' },
  { key: 'slow_running', label: 'Slow running', color: 'var(--color-series-2)' },
  { key: 'scrap', label: 'Scrap', color: 'var(--color-series-3)' },
  { key: 'idle_energy', label: 'Idle energy', color: 'var(--color-series-4)' },
] as const

const WIDTH = 760
const HEIGHT = 260
const PAD = { top: 12, right: 8, bottom: 28, left: 56 }
const GAP = 2
const RADIUS = 4

const showTable = ref(false)
const hover = ref<number | null>(null)

const totals = computed(() => props.daily.map(d => SERIES.reduce((sum, s) => sum + (d[s.key] || 0), 0)))
const maxTotal = computed(() => niceMax(Math.max(1, ...totals.value)))
const plotWidth = WIDTH - PAD.left - PAD.right
const plotHeight = HEIGHT - PAD.top - PAD.bottom
const step = computed(() => plotWidth / Math.max(1, props.daily.length))
const barWidth = computed(() => Math.max(3, Math.min(18, step.value - 3)))

function niceMax(value: number): number {
  const power = 10 ** Math.floor(Math.log10(value))
  const nice = [1, 2, 2.5, 5, 10].find(n => n * power >= value) ?? 10
  return nice * power
}

function y(value: number): number {
  return PAD.top + plotHeight - (value / maxTotal.value) * plotHeight
}

const ticks = computed(() => [0, 0.25, 0.5, 0.75, 1].map(f => f * maxTotal.value))

const bars = computed(() => props.daily.map((day, index) => {
  // Stacks the four loss types bottom-up with a 2px gap; only the top segment gets rounded corners
  const x = PAD.left + index * step.value + (step.value - barWidth.value) / 2
  let base = 0
  const visible = SERIES.filter(s => (day[s.key] || 0) > 0)
  const segments = visible.map((series, i) => {
    const value = day[series.key]
    const top = y(base + value)
    const bottom = y(base) - (base > 0 ? GAP : 0)
    base += value
    const height = Math.max(0, bottom - top)
    const isTop = i === visible.length - 1
    return { key: series.key, color: series.color, x, top, height, isTop }
  })
  return { day, x, segments }
}))

function segmentPath(seg: { x: number, top: number, height: number, isTop: boolean }): string {
  const w = barWidth.value
  if (!seg.isTop || seg.height < RADIUS) return `M${seg.x},${seg.top}h${w}v${seg.height}h${-w}Z`
  const r = Math.min(RADIUS, w / 2)
  return `M${seg.x},${seg.top + seg.height}V${seg.top + r}Q${seg.x},${seg.top} ${seg.x + r},${seg.top}`
    + `H${seg.x + w - r}Q${seg.x + w},${seg.top} ${seg.x + w},${seg.top + r}V${seg.top + seg.height}Z`
}

const labelEvery = computed(() => Math.ceil(props.daily.length / 8))
const hovered = computed(() => (hover.value === null ? null : props.daily[hover.value]))
const tooltipLeft = computed(() => {
  // Centre of the hovered bar as a percentage of the chart width; the info box sits beside it, never over it
  if (hover.value === null) return 0
  return ((PAD.left + hover.value * step.value + step.value / 2) / WIDTH) * 100
})
</script>

<template>
  <div>
    <div class="mb-3 flex flex-wrap items-center justify-between gap-3">
      <ul class="flex flex-wrap gap-4 text-xs text-ink-soft" aria-label="Legend">
        <li v-for="series in SERIES" :key="series.key" class="flex items-center gap-1.5">
          <span class="inline-block h-2.5 w-2.5 rounded-sm" :style="{ background: series.color }" />{{ series.label }}
        </li>
      </ul>
      <button class="text-xs text-ink-soft underline hover:text-ink" @click="showTable = !showTable">
        {{ showTable ? 'Show chart' : 'Show table' }}
      </button>
    </div>

    <div v-if="!showTable" class="relative">
      <svg :viewBox="`0 0 ${WIDTH} ${HEIGHT}`" class="h-auto w-full" role="img" aria-label="Daily losses in RM by loss type">
        <g v-for="tick in ticks" :key="tick">
          <line :x1="PAD.left" :x2="WIDTH - PAD.right" :y1="y(tick)" :y2="y(tick)" stroke="var(--line)" stroke-width="1" />
          <text :x="PAD.left - 8" :y="y(tick) + 4" text-anchor="end" class="fill-ink-soft" font-size="11">{{ rm(tick) }}</text>
        </g>
        <g v-for="(bar, index) in bars" :key="bar.day.date" class="cursor-pointer">
          <rect
            :x="PAD.left + index * step"
            :y="PAD.top"
            :width="step"
            :height="plotHeight"
            fill="transparent"
            @mouseenter="hover = index"
            @mouseleave="hover = null"
            @click="emit('select', bar.day.date, null)"
          />
          <path
            v-for="seg in bar.segments"
            :key="seg.key"
            :d="segmentPath(seg)"
            :fill="seg.color"
            :opacity="hover === null || hover === index ? 1 : 0.45"
            @mouseenter="hover = index"
            @mouseleave="hover = null"
            @click="emit('select', bar.day.date, seg.key)"
          />
          <text
            v-if="index % labelEvery === 0"
            :x="bar.x + barWidth / 2"
            :y="HEIGHT - 8"
            text-anchor="middle"
            class="pointer-events-none fill-ink-soft"
            font-size="11"
          >{{ bar.day.date.slice(5) }}</text>
        </g>
      </svg>
      <div
        v-if="hovered"
        class="pointer-events-none absolute top-0 z-10 w-48 rounded-lg border border-line bg-panel p-3 text-xs shadow-lg"
        :style="tooltipLeft < 50
          ? { left: `calc(${tooltipLeft}% + 16px)` }
          : { left: `calc(${tooltipLeft}% - 16px)`, transform: 'translateX(-100%)' }"
      >
        <p class="mb-1 font-medium">{{ shortDate(hovered.date) }}</p>
        <p v-for="series in SERIES" :key="series.key" class="flex items-center justify-between gap-2">
          <span class="flex items-center gap-1.5"><span class="inline-block h-2 w-2 rounded-sm" :style="{ background: series.color }" />{{ series.label }}</span>
          <span class="num">{{ rm(hovered[series.key]) }}</span>
        </p>
        <p class="mt-1 flex justify-between border-t border-line pt-1 font-medium">
          <span>Total</span><span class="num">{{ rm(totals[hover ?? 0]) }}</span>
        </p>
        <p class="mt-1 text-ink-soft">Click a colour to see those losses</p>
      </div>
    </div>

    <div v-else class="max-h-72 overflow-auto">
      <table class="table">
        <thead>
          <tr><th>Date</th><th v-for="series in SERIES" :key="series.key" class="text-right">{{ series.label }}</th><th class="text-right">Total</th></tr>
        </thead>
        <tbody>
          <tr v-for="(day, index) in daily" :key="day.date">
            <td><button class="underline hover:text-ink" @click="emit('select', day.date, null)">{{ day.date }}</button></td>
            <td v-for="series in SERIES" :key="series.key" class="num text-right">
              <button v-if="day[series.key]" class="hover:underline" @click="emit('select', day.date, series.key)">{{ rm(day[series.key]) }}</button>
              <span v-else>{{ rm(0) }}</span>
            </td>
            <td class="num text-right font-medium">{{ rm(totals[index]) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
