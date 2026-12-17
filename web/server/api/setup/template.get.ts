export default defineEventHandler(async (event) => {
  // Draft factory settings for the setup wizard
  return await callBackend(event, `/api/setup/template`)
})
