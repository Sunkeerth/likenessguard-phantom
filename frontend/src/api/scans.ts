import api from './client'
import type { ScanJob } from '../types'

export const uploadScan = (file: File, platform: string, content_url?: string) => {
  const fd = new FormData()
  fd.append('file', file)
  fd.append('platform', platform)
  if (content_url) fd.append('content_url', content_url)
  return api.post<ScanJob>('/scans/upload', fd).then((r) => r.data)
}

export const getScan = (id: string) =>
  api.get<ScanJob>(`/scans/${id}`).then((r) => r.data)
