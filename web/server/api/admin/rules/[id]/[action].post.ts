const ACTIONS = ['approve', 'reject', 'rollback']

export default defineEventHandler(async (event) => {
  // Approves, rejects or rolls back a rule
  const action = getRouterParam(event, 'action') ?? ''
  if (!ACTIONS.includes(action)) {
    throw createError({ statusCode: 404, statusMessage: 'Not found', data: { detail: 'Unknown action' } })
  }
  const body = await readBody(event).catch(() => ({}))
  return await callBackend(event, `/api/admin/rules/${idParam(event)}/${action}`, { method: 'POST', body: body ?? {} })
})
