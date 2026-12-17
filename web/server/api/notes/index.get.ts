export default defineEventHandler(async (event) => {
  // Shift notes, filtered by review status
  return await callBackend(event, `/api/notes`, { query: getQuery(event) })
})
