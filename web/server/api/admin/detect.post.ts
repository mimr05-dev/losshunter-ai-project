export default defineEventHandler(async (event) => {
  // Recalculates losses for a date range
  const body = await readBody(event)
  return await callBackend(event, `/api/admin/detect`, { method: 'POST', body })
})
