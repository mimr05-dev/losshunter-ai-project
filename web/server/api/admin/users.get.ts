export default defineEventHandler(async (event) => {
  // All user accounts
  return await callBackend(event, `/api/admin/users`)
})
