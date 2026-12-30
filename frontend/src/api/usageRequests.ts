import api from './client'

export interface UsageRequest {
  id: string
  original_content_id: string
  uploader_handle: string
  platform: string
  intended_use: string
  detected_by: string
  is_modified: boolean | null
  modified_ratio: number | null
  status: string
  owner_note: string | null
  expires_at: string | null
  decided_at: string | null
  created_at: string
}

export const listUsageRequests = () =>
  api.get<UsageRequest[]>('/usage-requests').then((r) => r.data)

export const decideUsageRequest = (id: string, approve: boolean, note?: string) =>
  api.post<UsageRequest>(`/usage-requests/${id}/decision`, { approve, note }).then((r) => r.data)

/** The comparison image needs the auth header, which a plain <img src> can't send. */
export const getUsageComparisonBlobUrl = (id: string) =>
  api.get(`/usage-requests/${id}/comparison`, { responseType: 'blob' }).then((r) => URL.createObjectURL(r.data))
