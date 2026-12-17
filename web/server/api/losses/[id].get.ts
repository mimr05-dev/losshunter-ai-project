export default defineEventHandler(async (event) => {
  // One loss with its evidence
  return await callBackend(event, `/api/losses/${idParam(event)}`)
})
