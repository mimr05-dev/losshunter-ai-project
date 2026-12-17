export default defineEventHandler(async (event) => {
  // Mark resolved once the machine has been fixed
  const body = await readBody(event)
  return await callBackend(event, `/api/losses/${idParam(event)}/resolve`, { method: 'POST', body })
})
