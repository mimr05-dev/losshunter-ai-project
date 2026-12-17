export default defineEventHandler(async (event) => {
  // Runs the AI cause finder on one loss
  return await callBackend(event, `/api/losses/${idParam(event)}/analyse`, { method: 'POST' })
})
