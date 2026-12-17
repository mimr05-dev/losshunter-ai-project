export default defineEventHandler(async (event) => {
  // Forwards the email verification token
  const body = await readBody(event)
  return await callBackend(event, `/api/auth/verify`, { method: 'POST', body })
})
