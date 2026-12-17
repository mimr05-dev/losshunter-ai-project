export default defineEventHandler(async (event) => {
  // Creates a verified account
  const body = await readBody(event)
  return await callBackend(event, `/api/admin/users`, { method: 'POST', body })
})
