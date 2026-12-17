export interface SessionUser {
  id: number
  email: string
  full_name: string
  role: 'supervisor' | 'manager' | 'admin'
  lines: string[]
  is_verified: boolean
  is_active: boolean
}

export function useUser() {
  // Shared logged-in user, loaded once from /api/auth/me
  const user = useState<SessionUser | null>('user', () => null)
  const loaded = useState<boolean>('user-loaded', () => false)

  async function refresh() {
    const headers = import.meta.server ? useRequestHeaders(['cookie']) : undefined
    try {
      user.value = await $fetch<SessionUser>('/api/auth/me', { headers })
    }
    catch {
      user.value = null
    }
    loaded.value = true
  }

  async function logout() {
    await $fetch('/api/auth/logout', { method: 'POST' })
    user.value = null
    await navigateTo('/login')
  }

  const can = (...roles: SessionUser['role'][]) => Boolean(user.value && roles.includes(user.value.role))

  return { user, loaded, refresh, logout, can }
}
