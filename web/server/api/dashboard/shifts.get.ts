export default defineEventHandler(async (event) => {
  // Shift codes and times
  return await callBackend(event, `/api/dashboard/shifts`)
})
