export default defineEventHandler(async (event) => {
  // Changes a user's role, lines or active flag
  const body = await readBody(event)
  return await callBackend(event, `/api/admin/users/${idParam(event)}`, { method: 'PATCH', body })
})
