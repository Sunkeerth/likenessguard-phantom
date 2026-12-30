import api from './client'
import type { Original } from '../types'

export const listOriginals = () =>
  api.get<Original[]>('/originals').then((r) => r.data)

export const registerOriginal = (file: File, title: string, original_url?: string) => {
  const fd = new FormData()
  fd.append('file', file)
  fd.append('title', title)
  if (original_url) fd.append('original_url', original_url)
  return api.post<Original>('/originals', fd).then((r) => r.data)
}
