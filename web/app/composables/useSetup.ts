export function useSetup() {
  // Whether factory settings exist yet, checked once per visit and after the wizard saves
  const configured = useState<boolean | null>('setup-configured', () => null)

  async function refresh() {
    const headers = import.meta.server ? useRequestHeaders(['cookie']) : undefined
    try {
      const status = await $fetch<{ configured: boolean }>('/api/setup/status', { headers })
      configured.value = status.configured
    }
    catch {
      configured.value = null
    }
  }

  return { configured, refresh }
}
