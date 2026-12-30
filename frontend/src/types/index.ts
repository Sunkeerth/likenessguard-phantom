export interface User {
  id: string
  email: string
  full_name: string
  role: string
  identity_verified: boolean
  is_enrolled: boolean
  created_at: string
}

export interface TokenOut {
  access_token: string
  token_type: string
}

export interface Original {
  id: string
  title: string
  original_url: string | null
  media_type: string
  file_sha256: string
  frames_indexed: number
  duration_s: number
  created_at: string
  protected: boolean
}

export interface Case {
  id: string
  case_type: 'likeness' | 'content_reuse'
  owner_id: string
  platform: string
  content_url: string | null
  original_content_id: string | null
  modified_ratio: number | null
  is_modified: boolean | null
  similarity: number
  matched_frames: number
  deepfake_score: number | null
  status: CaseStatus
  review_note: string | null
  owner_decision: string | null
  owner_note: string | null
  platform_reference: string | null
  created_at: string
  updated_at: string
}

export type CaseStatus =
  | 'pending_review'
  | 'awaiting_owner'
  | 'allowed'
  | 'report_ready'
  | 'submitted'
  | 'dismissed'

export interface ScanJob {
  id: string
  source_type: string
  platform: string
  content_url: string | null
  status: 'queued' | 'processing' | 'done' | 'failed'
  error: string | null
  faces_found: number
  cases_opened: number
  created_at: string
  finished_at: string | null
}
