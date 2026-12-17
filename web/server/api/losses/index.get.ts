export default defineEventHandler(async (event) => {
  // Paged, filtered list of losses
  return await callBackend(event, `/api/losses`, { query: getQuery(event) })
})
