export default defineEventHandler(async (event) => {
  // OEE, energy and losses per machine
  return await callBackend(event, `/api/dashboard/machines`, { query: getQuery(event) })
})
