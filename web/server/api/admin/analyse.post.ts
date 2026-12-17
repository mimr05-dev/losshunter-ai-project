export default defineEventHandler(async (event) => {
  // Runs the cause finder on pending losses
  const body = await readBody(event)
  return await callBackend(event, `/api/admin/analyse`, { method: 'POST', body })
})
