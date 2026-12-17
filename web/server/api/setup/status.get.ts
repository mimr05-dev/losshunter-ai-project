export default defineEventHandler(async (event) => {
  // Whether the factory has been set up yet
  return await callBackend(event, `/api/setup/status`)
})
