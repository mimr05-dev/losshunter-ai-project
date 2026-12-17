export default defineEventHandler(async (event) => {
  // One report with its full content
  return await callBackend(event, `/api/reports/${idParam(event)}`)
})
