interface LoginResponse {
  access_token: string
  token_type: string
  user: Record<string, unknown>
}

export default defineEventHandler(async (event) => {
  // Logs in at the backend and keeps the token in an httpOnly cookie the browser's JavaScript cannot read
  const body = await readBody(event)
  const result = await callBackend<LoginResponse>(event, '/api/auth/login', { method: 'POST', body })
  const { cookieSecure } = useRuntimeConfig()
  setCookie(event, SESSION_COOKIE, result.access_token, {
    httpOnly: true,
    sameSite: 'strict',
    secure: Boolean(cookieSecure),
    path: '/',
    maxAge: 60 * 60 * 8,
  })
  return { user: result.user }
})
