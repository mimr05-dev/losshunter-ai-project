export default defineEventHandler(async (event) => {
  // Shift notes held back by the safety screen
  return await callBackend(event, `/api/admin/quarantine`)
})
