export default defineEventHandler(async (event) => {
  // Rule suggestions and active rules
  return await callBackend(event, `/api/admin/rules`)
})
