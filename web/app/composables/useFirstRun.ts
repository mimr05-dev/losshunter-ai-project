export function useFirstRun() {
  // Whether the desktop app still needs its first admin, checked once per visit and after the admin is created
  const needsAdmin = useState<boolean | null>('first-run-needs-admin', () => null)

  async function refresh() {
    try {
      const status = await $fetch<{ needs_admin: boolean }>('/api/setup/first-run')
      needsAdmin.value = status.needs_admin
    }
    catch {
      needsAdmin.value = false
    }
  }

  return { needsAdmin, refresh }
}
