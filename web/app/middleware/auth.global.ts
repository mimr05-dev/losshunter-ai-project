const PUBLIC_PAGES = ['/login', '/signup', '/verify', '/first-run']

export default defineNuxtRouteMiddleware(async (to) => {
  // Sends visitors who are not logged in to the login page, opens the first-run page until the desktop app has an
  // admin, opens the setup wizard until the factory is set up, and blocks pages their role cannot use
  const { user, loaded, refresh } = useUser()
  if (!loaded.value) await refresh()
  if (!user.value) {
    const firstRun = useFirstRun()
    if (firstRun.needsAdmin.value === null) await firstRun.refresh()
    if (firstRun.needsAdmin.value && to.path !== '/first-run') return navigateTo({ path: '/first-run', query: to.query })
    if (!firstRun.needsAdmin.value && to.path === '/first-run') return navigateTo('/login')
  }
  if (PUBLIC_PAGES.includes(to.path)) {
    if (user.value) return navigateTo('/')
    return
  }
  if (!user.value) return navigateTo(`/login?next=${encodeURIComponent(to.fullPath)}`)
  const setup = useSetup()
  if (setup.configured.value === null) await setup.refresh()
  if (setup.configured.value === false && to.path !== '/setup') return navigateTo('/setup')
  const roles = to.meta.roles as string[] | undefined
  if (roles && !roles.includes(user.value.role)) return navigateTo('/')
})
