import api from './client'

export interface ApiClientListItem {
  id: string
  name: string
  is_active: boolean
  created_at: string
}

export interface ApiClientCreated {
  id: string
  name: string
  api_key: string
}

export const listApiClients = () => api.get<ApiClientListItem[]>('/admin/api-clients').then((r) => r.data)
export const createApiClient = (name: string) => api.post<ApiClientCreated>('/admin/api-clients', { name }).then((r) => r.data)
export const deactivateApiClient = (id: string) => api.delete(`/admin/api-clients/${id}`).then((r) => r.data)

export interface DBStats {
  database_backend: string
  vector_backend: string
  users_total: number
  users_by_role: Record<string, number>
  originals_total: number
  cases_total: number
  cases_by_status: Record<string, number>
  scan_jobs_total: number
  usage_requests_total: number
  ai_use_requests_total: number
  api_clients_active: number
  audit_log_entries: number
  agent_runs_total: number
  agent_tasks_total: number
  vector_face_templates: number | null
  vector_content_frames: number | null
}

export const getDBStats = () => api.get<DBStats>('/admin/stats').then((r) => r.data)
