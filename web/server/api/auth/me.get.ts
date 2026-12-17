export default defineEventHandler(async (event) => {
  // Returns the logged-in user
  return await callBackend(event, `/api/auth/me`)
})
