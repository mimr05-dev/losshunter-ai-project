export default defineEventHandler(async (event) => {
  // Builds a report for a period
  const body = await readBody(event)
  return await callBackend(event, `/api/reports/build`, { method: 'POST', body })
})
