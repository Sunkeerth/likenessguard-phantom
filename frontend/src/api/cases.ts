import api from './client'
import type { Case } from '../types'

export const listCases = (status?: string) =>
  api.get<Case[]>('/cases', { params: status ? { status } : {} }).then((r) => r.data)

export const getCase = (id: string) =>
  api.get<Case>(`/cases/${id}`).then((r) => r.data)

export const decide = (
  id: string,
  decision: 'allow' | 'block',
  note?: string,
  signature?: string,
  declaration_accepted?: boolean,
) =>
  api
    .post<Case>(`/cases/${id}/decision`, { decision, note, signature, declaration_accepted })
    .then((r) => r.data)

/** These need the auth header, which a plain <img src> / <a href> can't send. */
export const getEvidenceBlobUrl = (id: string) =>
  api.get(`/cases/${id}/evidence`, { responseType: 'blob' }).then((r) => URL.createObjectURL(r.data))

export const downloadReport = async (id: string, filename: string) => {
  const res = await api.get(`/cases/${id}/report.pdf`, { responseType: 'blob' })
  const blobUrl = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = blobUrl
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(blobUrl)
}

export const getSubmissionPack = (id: string) =>
  api.get(`/cases/${id}/submission-pack`).then((r) => r.data)
