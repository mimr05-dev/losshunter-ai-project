export default defineEventHandler(async (event) => {
  // Emails the report and posts the Telegram summary
  return await callBackend(event, `/api/reports/${idParam(event)}/send`, { method: 'POST' })
})
