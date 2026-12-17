interface HealthResponse {
  status: string
  database: string
  ai: string
  llm_provider: string
}

export default defineEventHandler(async (event): Promise<HealthResponse> => {
  // Forwards the request to the FastAPI backend
  return await callBackend<HealthResponse>(event, '/api/health')
})
