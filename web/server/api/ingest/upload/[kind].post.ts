const KINDS = ['events', 'counts', 'meter', 'notes', 'bills']

export default defineEventHandler(async (event) => {
  // Passes a CSV or Excel upload through to the backend as multipart form data
  const kind = getRouterParam(event, 'kind') ?? ''
  if (!KINDS.includes(kind)) {
    throw createError({ statusCode: 404, statusMessage: 'Not found', data: { detail: 'Unknown data type' } })
  }
  const parts = await readMultipartFormData(event)
  const file = parts?.find(part => part.name === 'file')
  if (!file?.filename) {
    throw createError({ statusCode: 422, statusMessage: 'No file', data: { detail: 'Choose a file to upload' } })
  }
  const form = new FormData()
  form.append('file', new Blob([file.data]), file.filename)
  return await callBackend(event, `/api/ingest/upload/${kind}`, { method: 'POST', body: form })
})
