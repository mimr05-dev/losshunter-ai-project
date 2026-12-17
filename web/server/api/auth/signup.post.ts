export default defineEventHandler(async (event) => {
  // Forwards the sign-up form to the backend
  const body = await readBody(event)
  return await callBackend(event, `/api/auth/signup`, { method: 'POST', body })
})
