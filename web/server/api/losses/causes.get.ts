export default defineEventHandler(async (event) => {
  // Allowed causes and actions from factory.yaml
  return await callBackend(event, `/api/losses/causes`)
})
