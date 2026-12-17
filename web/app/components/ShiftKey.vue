<script setup lang="ts">
const { shifts, partOfDay } = useShifts()
</script>

<template>
  <p v-if="shifts.length" class="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-soft">
    <span class="font-medium uppercase tracking-[0.12em]">Shifts</span>
    <span v-for="shift in shifts" :key="shift.code"><b class="text-ink">{{ shift.code }}</b> {{ shift.start }}–{{ shift.end }} {{ partOfDay(shift.start) }}</span>
    <span><b class="text-ink">day</b> whole day</span>
  </p>
</template>
