export default defineEventHandler(async (event) => {
  // Current factory settings
  return await callBackend(event, `/api/admin/factory`)
})
