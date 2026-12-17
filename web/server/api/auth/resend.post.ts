export default defineEventHandler(async (event) => {
  // Asks the backend to send a new verification link
  const body = await readBody(event)
  return await callBackend(event, `/api/auth/resend`, { method: 'POST', body })
})
