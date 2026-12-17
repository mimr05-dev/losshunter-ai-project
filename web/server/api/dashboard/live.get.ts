export default defineEventHandler(async (event) => {
  // Latest readings and today's losses
  return await callBackend(event, `/api/dashboard/live`)
})
