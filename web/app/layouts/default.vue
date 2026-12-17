<script setup lang="ts">
const { user, logout, can } = useUser()
const route = useRoute()

const links = computed(() => [
  { to: '/', label: 'Dashboard', show: true },
  { to: '/losses', label: 'Losses', show: true },
  { to: '/machines', label: 'Machines', show: true },
  { to: '/reports', label: 'Reports', show: true },
  { to: '/chat', label: 'Ask LossHunter', show: true },
  { to: '/notes', label: 'Shift notes', show: true },
  { to: '/upload', label: 'Load data', show: can('manager', 'admin') },
  { to: '/admin/rules', label: 'Learning rules', show: can('manager', 'admin') },
  { to: '/admin/quarantine', label: 'Safety screen', show: can('manager', 'admin') },
  { to: '/admin/settings', label: 'Factory settings', show: can('admin') },
  { to: '/admin/users', label: 'Users', show: can('admin') },
  { to: '/admin/audit', label: 'Audit log', show: can('admin') },
].filter(link => link.show))

function active(path: string) {
  return path === '/' ? route.path === '/' : route.path.startsWith(path)
}
</script>

<template>
  <div class="min-h-screen md:flex">
    <aside class="border-b border-line bg-panel md:sticky md:top-0 md:flex md:h-screen md:w-60 md:shrink-0 md:flex-col md:border-b-0 md:border-r">
      <div class="flex items-center justify-between gap-2 px-5 py-5">
        <div class="flex items-center gap-2">
          <span class="inline-block h-3 w-3 rounded-sm bg-accent shadow-[0_0_10px_var(--accent-glow)]" />
          <NuxtLink to="/" class="whitespace-nowrap font-display text-lg font-semibold tracking-tight">LossHunter<span class="text-accent"> AI</span></NuxtLink>
        </div>
        <div class="md:hidden"><ThemeToggle /></div>
      </div>
      <nav class="flex gap-1 overflow-x-auto px-3 pb-3 md:flex-col md:overflow-visible">
        <NuxtLink
          v-for="link in links"
          :key="link.to"
          :to="link.to"
          class="whitespace-nowrap rounded-lg px-3 py-2 text-sm"
          :class="active(link.to) ? 'bg-accent/10 font-medium text-accent shadow-[inset_2px_0_0_var(--accent)]' : 'text-ink-soft hover:bg-panel-2 hover:text-ink'"
        >
          {{ link.label }}
        </NuxtLink>
      </nav>
      <div v-if="user" class="hidden border-t border-line px-5 py-4 text-sm md:mt-auto md:block">
        <p class="truncate font-medium">{{ user.full_name }}</p>
        <p class="truncate text-xs text-ink-soft">
          {{ user.role }}<span v-if="user.role === 'supervisor'"> · {{ user.lines.join(', ') || 'no lines yet' }}</span>
        </p>
        <div class="mt-3 flex items-center justify-between">
          <button class="text-xs text-ink-soft underline hover:text-ink" @click="logout">Log out</button>
          <ThemeToggle />
        </div>
      </div>
    </aside>
    <main class="min-w-0 flex-1 px-4 py-6 md:px-8">
      <div v-if="user" class="mb-4 flex justify-end md:hidden">
        <button class="text-xs text-ink-soft underline" @click="logout">Log out</button>
      </div>
      <slot />
    </main>
  </div>
</template>
