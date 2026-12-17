const KINDS = ['events', 'counts', 'meter', 'notes', 'bills']

export default defineEventHandler(async (event) => {
  // Downloads the CSV template for one data type
  const kind = getRouterParam(event, 'kind') ?? ''
  if (!KINDS.includes(kind)) {
    throw createError({ statusCode: 404, statusMessage: 'Not found', data: { detail: 'Unknown data type' } })
  }
  const text = await callBackend<string>(event, `/api/ingest/templates/${kind}`, { responseType: 'text' })
  setResponseHeader(event, 'Content-Type', 'text/csv; charset=utf-8')
  setResponseHeader(event, 'Content-Disposition', `attachment; filename="${kind}-template.csv"`)
  return text
})
