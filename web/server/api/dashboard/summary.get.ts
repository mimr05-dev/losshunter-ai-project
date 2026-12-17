export default defineEventHandler(async (event) => {
  // Headline figures and the daily loss trend
  return await callBackend(event, `/api/dashboard/summary`, { query: getQuery(event) })
})
