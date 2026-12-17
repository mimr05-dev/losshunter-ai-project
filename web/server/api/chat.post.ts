export default defineEventHandler(async (event) => {
  // Sends a question to the chatbot
  const body = await readBody(event)
  return await callBackend(event, `/api/chat`, { method: 'POST', body })
})
