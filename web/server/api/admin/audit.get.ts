export default defineEventHandler(async (event) => {
  // Audit log entries
  return await callBackend(event, `/api/admin/audit`, { query: getQuery(event) })
})
