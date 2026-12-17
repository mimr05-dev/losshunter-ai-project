export default defineEventHandler(async (event) => {
  // Saves new factory settings after the backend validates them
  const body = await readBody(event)
  return await callBackend(event, '/api/admin/factory', { method: 'PUT', body })
})
