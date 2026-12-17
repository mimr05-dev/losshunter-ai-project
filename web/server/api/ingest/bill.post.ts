export default defineEventHandler(async (event) => {
  // Passes a bill image or text file through to the backend for OCR and extraction
  const parts = await readMultipartFormData(event)
  const file = parts?.find(part => part.name === 'file')
  if (!file?.filename) {
    throw createError({ statusCode: 422, statusMessage: 'No file', data: { detail: 'Choose a bill to upload' } })
  }
  const form = new FormData()
  form.append('file', new Blob([file.data]), file.filename)
  return await callBackend(event, '/api/ingest/bill', { method: 'POST', body: form })
})
