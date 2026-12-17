const PUBLIC_PAGES = ['/login', '/signup', '/verify']

export default defineNuxtRouteMiddleware(async (to) => {
  // Sends visitors who are not logged in to the login page, opens the setup wizard until the factory is set up,
  // and blocks pages their role cannot use
  const { user, loaded, refresh } = useUser()
  if (!loaded.value) await refresh()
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
