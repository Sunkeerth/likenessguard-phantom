import { useState, useRef } from 'react'
import type { FormEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Image, Upload, Shield, ExternalLink, X, Download, FileText } from 'lucide-react'
import toast from 'react-hot-toast'
import { listOriginals, registerOriginal } from '../api/originals'
import { downloadProtectedFile, getCertificate } from '../api/protect'
import { getErrorMessage } from '../api/errors'

function timeAgo(iso: string): string {
  const seconds = Math.floor((Date.now() - new Date(iso).getTime()) / 1000)
  if (seconds < 60) return 'just now'
  const mins = Math.floor(seconds / 60)
  if (mins < 60) return `${mins}m ago`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days}d ago`
  return new Date(iso).toLocaleDateString()
}

function RegisterModal({ onClose }: { onClose: () => void }) {
  const [title, setTitle] = useState('')
  const [url, setUrl] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const qc = useQueryClient()

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!file) return
    setBusy(true)
    try {
      await registerOriginal(file, title, url || undefined)
      qc.invalidateQueries({ queryKey: ['originals'] })
      toast.success('Content registered and fingerprinted!')
      onClose()
    } catch (err: any) {
      toast.error(getErrorMessage(err, 'Registration failed'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="card w-full max-w-md p-6">
        <div className="flex items-center justify-between mb-5">
          <h3 className="text-lg font-semibold text-slate-900">Register Original Content</h3>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600"><X size={20} /></button>
        </div>

        <div className="mb-4 p-3 bg-brand-50 border border-brand-100 rounded-lg flex gap-2">
          <Shield size={16} className="text-brand-600 mt-0.5 shrink-0" />
          <p className="text-xs text-brand-700">Your content will be watermarked and fingerprinted. Any AI-modified repost will be detected and you'll be notified instantly.</p>
        </div>

        <form onSubmit={submit} className="space-y-4">
          <div>
            <label className="label">Title</label>
            <input className="input" required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="My original photo — Nov 2026" />
          </div>
          <div>
            <label className="label">Original post URL (optional)</label>
            <input className="input" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://www.instagram.com/p/…" />
          </div>
          <div>
            <label className="label">File</label>
            <div
              onClick={() => fileRef.current?.click()}
              className={`border-2 border-dashed rounded-lg p-6 text-center cursor-pointer transition-colors ${
                file ? 'border-brand-400 bg-brand-50' : 'border-slate-200 hover:border-brand-300'
              }`}
            >
              <input ref={fileRef} type="file" accept="image/*,video/*" className="hidden" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              {file ? (
                <div>
                  <Upload size={20} className="mx-auto text-brand-500 mb-1" />
                  <p className="text-sm text-brand-700 font-medium">{file.name}</p>
                  <p className="text-xs text-slate-500">{(file.size / 1024).toFixed(0)} KB</p>
                </div>
              ) : (
                <div>
                  <Upload size={20} className="mx-auto text-slate-400 mb-1" />
                  <p className="text-sm text-slate-600">Click to select image or video</p>
                </div>
              )}
            </div>
          </div>
          <div className="flex gap-3 pt-1">
            <button type="button" onClick={onClose} className="btn-outline flex-1 justify-center">Cancel</button>
            <button type="submit" disabled={!file || busy} className="btn-primary flex-1 justify-center">
              {busy ? <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" /> : 'Register & Protect'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function CertificateModal({ title, cert, onClose }: { title: string; cert: { manifest: Record<string, unknown>; signature: string }; onClose: () => void }) {
  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="card w-full max-w-lg p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold text-slate-900">Ownership certificate</h3>
            <p className="text-xs text-slate-500">{title}</p>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600"><X size={20} /></button>
        </div>
        <div className="space-y-3">
          <div>
            <div className="label mb-1">Manifest</div>
            <pre className="bg-slate-900 text-emerald-400 text-[11px] rounded-lg p-3 overflow-x-auto max-h-64">
              {JSON.stringify(cert.manifest, null, 2)}
            </pre>
          </div>
          <div>
            <div className="label mb-1">Signature</div>
            <pre className="bg-slate-100 text-slate-700 text-[11px] rounded-lg p-3 overflow-x-auto break-all whitespace-pre-wrap">
              {cert.signature}
            </pre>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function Originals() {
  const [showModal, setShowModal] = useState(false)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [certFor, setCertFor] = useState<{ title: string; cert: { manifest: Record<string, unknown>; signature: string } } | null>(null)
  const { data: originals = [], isLoading } = useQuery({ queryKey: ['originals'], queryFn: listOriginals })

  const download = async (id: string, title: string) => {
    setBusyId(id)
    try {
      await downloadProtectedFile(id, `${title}-protected`)
    } catch {
      toast.error('Download failed — the protected file may be missing on the server')
    } finally {
      setBusyId(null)
    }
  }

  const viewCertificate = async (id: string, title: string) => {
    setBusyId(id)
    try {
      const cert = await getCertificate(id)
      setCertFor({ title, cert })
    } catch {
      toast.error('Could not load certificate')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="p-8">
      {showModal && <RegisterModal onClose={() => setShowModal(false)} />}
      {certFor && <CertificateModal title={certFor.title} cert={certFor.cert} onClose={() => setCertFor(null)} />}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">My Content</h1>
          <p className="text-slate-500 mt-1">Register originals to protect them with watermark + fingerprint.</p>
        </div>
        <button onClick={() => setShowModal(true)} className="btn-primary">
          <Plus size={16} /> Register Content
        </button>
      </div>

      {isLoading ? (
        <div className="flex justify-center py-16"><div className="w-6 h-6 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" /></div>
      ) : originals.length === 0 ? (
        <div className="card flex flex-col items-center justify-center py-20 text-center">
          <Image size={40} className="text-slate-300 mb-4" />
          <h3 className="text-lg font-semibold text-slate-700">No content registered yet</h3>
          <p className="text-slate-400 text-sm mt-1 mb-5">Register your first original to start monitoring for unauthorized use.</p>
          <button onClick={() => setShowModal(true)} className="btn-primary"><Plus size={16} /> Register your first content</button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {originals.map((o) => (
            <div key={o.id} className="card p-5 hover:shadow-md transition-shadow">
              <div className="flex items-start justify-between mb-3">
                <div className="w-10 h-10 bg-brand-50 rounded-lg flex items-center justify-center">
                  <Shield size={18} className="text-brand-500" />
                </div>
                <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${o.protected ? 'bg-emerald-100 text-emerald-700' : 'bg-blue-100 text-blue-700'}`}>
                  {o.protected ? 'Watermarked' : 'Fingerprinted only'}
                </span>
              </div>
              <h3 className="font-semibold text-slate-900 mb-1 truncate">{o.title}</h3>
              <div className="text-xs text-slate-500 space-y-1">
                <div className="flex justify-between"><span>Type</span><span className="font-medium text-slate-700">{o.media_type}</span></div>
                <div className="flex justify-between"><span>Frames indexed</span><span className="font-medium text-slate-700">{o.frames_indexed}</span></div>
                <div className="flex justify-between"><span>Registered</span><span className="font-medium text-slate-700" title={new Date(o.created_at).toLocaleString()}>{timeAgo(o.created_at)}</span></div>
              </div>
              {o.original_url && (
                <a href={o.original_url} target="_blank" rel="noopener noreferrer" className="mt-3 text-xs text-brand-600 hover:text-brand-700 flex items-center gap-1">
                  View original post <ExternalLink size={11} />
                </a>
              )}
              {o.protected ? (
                <div className="mt-4 pt-3 border-t border-slate-100 flex gap-2">
                  <button
                    onClick={() => download(o.id, o.title)}
                    disabled={busyId === o.id}
                    className="btn-outline flex-1 justify-center text-xs py-1.5"
                    title="Download the watermarked file you should post"
                  >
                    {busyId === o.id ? <span className="w-3.5 h-3.5 border-2 border-slate-400 border-t-transparent rounded-full animate-spin" /> : <Download size={13} />}
                    Download
                  </button>
                  <button
                    onClick={() => viewCertificate(o.id, o.title)}
                    disabled={busyId === o.id}
                    className="btn-outline flex-1 justify-center text-xs py-1.5"
                    title="View the signed ownership certificate"
                  >
                    <FileText size={13} /> Certificate
                  </button>
                </div>
              ) : (
                <p className="mt-4 pt-3 border-t border-slate-100 text-xs text-slate-400">
                  No watermarked file — this was registered for detection only. Use <span className="text-slate-600 font-medium">Protect &amp; Post</span> next time to get a downloadable watermarked copy.
                </p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
