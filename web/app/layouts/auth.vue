<template>
  <div class="flex min-h-screen items-center justify-center px-4 py-10">
    <div class="w-full max-w-md">
      <div class="mb-6 flex items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          <span class="inline-block h-3 w-3 rounded-sm bg-accent shadow-[0_0_10px_var(--accent-glow)]" />
          <span class="font-display text-xl font-semibold tracking-tight">LossHunter<span class="text-accent"> AI</span></span>
        </div>
        <ThemeToggle />
      </div>
      <div class="card">
        <slot />
      </div>
      <p class="mt-4 text-xs text-ink-soft">
        Shows where your factory loses money on downtime and energy, and explains why. Supervisors make every decision.
      </p>
    </div>
  </div>
</template>
