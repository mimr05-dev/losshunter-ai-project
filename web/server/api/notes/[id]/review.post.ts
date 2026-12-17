export default defineEventHandler(async (event) => {
  // Approve or reject a shift note before the AI can read it
  const body = await readBody(event)
  return await callBackend(event, `/api/notes/${idParam(event)}/review`, { method: 'POST', body })
})
