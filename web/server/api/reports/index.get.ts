export default defineEventHandler(async (event) => {
  // Monthly reports and weekly summaries
  return await callBackend(event, `/api/reports`)
})
