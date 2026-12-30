import api from './client'

export interface AIUseRequest {
  id: string
  original_content_id: string
  requester_name: string
  operation: string
  purpose: string
  detected_by: string
  status: string
  owner_note: string | null
  expires_at: string | null
  decided_at: string | null
  created_at: string
}

export const listAIUseRequests = () =>
  api.get<AIUseRequest[]>('/ai-use-requests').then((r) => r.data)

export const decideAIUseRequest = (id: string, approve: boolean, note?: string) =>
  api.post<AIUseRequest>(`/ai-use-requests/${id}/decision`, { approve, note }).then((r) => r.data)
