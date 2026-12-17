export default defineEventHandler(async (event) => {
  // Approve, Dismiss or Wrong cause
  const body = await readBody(event)
  return await callBackend(event, `/api/losses/${idParam(event)}/decision`, { method: 'POST', body })
})
