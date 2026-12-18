export default defineEventHandler(async (event) => {
  // Creates the first admin with the setup code from the desktop app window
  const body = await readBody(event)
  return await callBackend(event, '/api/setup/first-admin', { method: 'POST', body })
})
