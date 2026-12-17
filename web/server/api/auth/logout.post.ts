export default defineEventHandler(async (event) => {
  // Records the logout at the backend and deletes the session cookie
  try {
    await callBackend(event, '/api/auth/logout', { method: 'POST' })
  }
  catch {
    // The cookie is removed even when the session had already expired
  }
  deleteCookie(event, SESSION_COOKIE, { path: '/' })
  return { message: 'Logged out' }
})
