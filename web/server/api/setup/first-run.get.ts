export default defineEventHandler(async (event) => {
  // Whether this install still needs its first admin account
  return await callBackend(event, '/api/setup/first-run')
})
