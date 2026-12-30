import api from './client'

export interface ProtectedContent {
  id: string
  title: string
  media_type: string
  mark_id: string
  cloaked: boolean
  download_url: string
  certificate: { manifest: Record<string, unknown>; signature: string }
}

export const protectContent = (
  file: File,
  title: string,
  cloak: boolean,
  original_url?: string,
  creator_handle?: string,
) => {
  const fd = new FormData()
  fd.append('file', file)
  fd.append('title', title)
  fd.append('cloak', String(cloak))
  if (original_url) fd.append('original_url', original_url)
  if (creator_handle) fd.append('creator_handle', creator_handle)
  return api.post<ProtectedContent>('/protect', fd).then((r) => r.data)
}

export const protectFromYouTube = (
  youtube_url: string,
  title?: string,
  creator_handle?: string,
) => {
  const fd = new FormData()
  fd.append('youtube_url', youtube_url)
  if (title) fd.append('title', title)
  if (creator_handle) fd.append('creator_handle', creator_handle)
  fd.append('cloak', 'false')
  return api.post<ProtectedContent>('/protect/from-youtube', fd).then((r) => r.data)
}

export interface Certificate {
  manifest: Record<string, unknown>
  signature: string
}

export const getCertificate = (contentId: string) =>
  api.get<Certificate>(`/protect/${contentId}/certificate`).then((r) => r.data)

/**
 * The download route requires a Bearer token, which a plain <a href> can't send —
 * so we fetch it as a blob through axios (which attaches the token) and hand the
 * browser a local object URL to save instead. Works for any content id, any time,
 * not just right after protecting it.
 */
export const downloadProtectedFile = async (contentId: string, filename: string) => {
  const res = await api.get(`/protect/${contentId}/download`, { responseType: 'blob' })
  const blobUrl = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = blobUrl
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(blobUrl)
}
