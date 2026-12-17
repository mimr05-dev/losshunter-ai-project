import type { H3Event } from 'h3'

export const SESSION_COOKIE = 'lh_session'

interface BackendOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH'
  body?: unknown
  query?: Record<string, unknown>
  responseType?: 'json' | 'text'
}

export async function callBackend<T>(event: H3Event, path: string, options: BackendOptions = {}): Promise<T> {
  // Forwards the request to the FastAPI backend with the session token and the browser's IP address
  const { apiBase } = useRuntimeConfig()
  const headers: Record<string, string> = {}
  const token = getCookie(event, SESSION_COOKIE)
  if (token) headers.Authorization = `Bearer ${token}`
  const ip = getRequestIP(event, { xForwardedFor: true })
  if (ip) headers['X-Forwarded-For'] = ip
  try {
    return await $fetch<T>(`${apiBase}${path}`, {
      method: options.method ?? 'GET',
      body: options.body as BodyInit | Record<string, unknown> | undefined,
      query: options.query,
      headers,
      responseType: options.responseType ?? 'json',
    } as Parameters<typeof $fetch>[1])
  }
  catch (error: unknown) {
    const err = error as { response?: { status?: number, headers?: Headers }, data?: { detail?: unknown } }
    const statusCode = err.response?.status ?? 502
    if (statusCode === 401) deleteCookie(event, SESSION_COOKIE, { path: '/' })
    const retryAfter = err.response?.headers?.get?.('retry-after')
    if (retryAfter) setResponseHeader(event, 'Retry-After', retryAfter)
    throw createError({
      statusCode,
      statusMessage: statusCode === 502 ? 'Backend unreachable' : 'Request failed',
      data: { detail: err.data?.detail ?? (statusCode === 502 ? 'The LossHunter API is not reachable.' : 'Request failed') },
    })
  }
}

export function idParam(event: H3Event, name = 'id'): number {
  // Reads a numeric route parameter, rejecting anything else
  const value = Number(getRouterParam(event, name))
  if (!Number.isInteger(value) || value <= 0) {
    throw createError({ statusCode: 400, statusMessage: 'Bad request', data: { detail: 'Invalid id' } })
  }
  return value
}
