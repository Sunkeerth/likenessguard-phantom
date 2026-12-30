import { useState, useRef, useEffect } from 'react'
import type { FormEvent, DragEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Upload, CheckCircle, AlertTriangle, Loader, ExternalLink, ScanSearch, FileVideo, FileImage } from 'lucide-react'
import toast from 'react-hot-toast'
import { uploadScan, getScan } from '../api/scans'
import { getErrorMessage } from '../api/errors'
import type { ScanJob } from '../types'

const PLATFORMS = ['instagram', 'youtube', 'other']

export default function ScanUpload() {
  const [file, setFile] = useState<File | null>(null)
  const [platform, setPlatform] = useState('instagram')
  const [contentUrl, setContentUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [job, setJob] = useState<ScanJob | null>(null)
  const [polling, setPolling] = useState(false)
  const [dragging, setDragging] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)

  useEffect(() => {
    if (!job || !polling) return
    intervalRef.current = setInterval(async () => {
      try {
        const updated = await getScan(job.id)
        setJob(updated)
        if (updated.status === 'done' || updated.status === 'failed') {
          setPolling(false)
          if (intervalRef.current) clearInterval(intervalRef.current)
          if (updated.status === 'done' && updated.cases_opened > 0) {
            toast.success(`${updated.cases_opened} case(s) opened — go to Cases to review`)
          } else if (updated.status === 'done') {
            toast('Scan complete — no matches found', { icon: 'ℹ️' })
          } else {
            toast.error(`Scan failed: ${updated.error}`)
          }
        }
      } catch {}
    }, 2000)
    return () => { if (intervalRef.current) clearInterval(intervalRef.current) }
  }, [job?.id, polling])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!file) return
    setBusy(true)
    try {
      const j = await uploadScan(file, platform, contentUrl || undefined)
      setJob(j)
      setPolling(true)
    } catch (err: any) {
      toast.error(getErrorMessage(err, 'Upload failed'))
    } finally {
      setBusy(false)
    }
  }

  const reset = () => { setFile(null); setJob(null); setPolling(false); setContentUrl('') }

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragging(false)
    const dropped = e.dataTransfer.files?.[0]
    if (dropped) setFile(dropped)
  }

  return (
    <div className="p-8 max-w-2xl">
      <div className="flex items-center gap-3 mb-6">
        <div className="w-10 h-10 bg-rose-50 rounded-xl flex items-center justify-center">
          <ScanSearch size={20} className="text-rose-600" />
        </div>
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Scan Upload</h1>
          <p className="text-sm text-slate-500 mt-0.5">Check a suspicious image or video against your protected originals</p>
        </div>
      </div>

      {/* Result card */}
      {job && (
        <div className={`card p-5 mb-6 border-l-4 overflow-hidden ${
          job.status === 'done' && job.cases_opened > 0 ? 'border-l-red-500' :
          job.status === 'done' ? 'border-l-emerald-500' :
          job.status === 'failed' ? 'border-l-red-500' : 'border-l-brand-500'
        }`}>
          <div className="flex items-center gap-3 mb-3">
            {job.status === 'queued' || job.status === 'processing' ? (
              <Loader size={20} className="text-brand-500 animate-spin" />
            ) : job.status === 'done' && job.cases_opened > 0 ? (
              <AlertTriangle size={20} className="text-red-500" />
            ) : job.status === 'done' ? (
              <CheckCircle size={20} className="text-emerald-500" />
            ) : (
              <AlertTriangle size={20} className="text-red-500" />
            )}
            <span className="font-medium text-slate-900 capitalize">{job.status === 'queued' ? 'Queued…' : job.status === 'processing' ? 'Scanning…' : job.status}</span>
          </div>

          {(job.status === 'queued' || job.status === 'processing') && (
            <div className="h-1 bg-slate-100 rounded-full overflow-hidden mb-1">
              <div className="h-full w-1/3 bg-brand-500 rounded-full animate-pulse" />
            </div>
          )}

          {(job.status === 'done' || job.status === 'failed') && (
            <div className="text-sm text-slate-700 space-y-1">
              <div className="flex justify-between"><span>Cases opened</span><span className="font-semibold">{job.cases_opened}</span></div>
              <div className="flex justify-between"><span>Faces found</span><span className="font-semibold">{job.faces_found}</span></div>
              {job.error && <p className="text-red-600 text-xs mt-2">{job.error}</p>}
            </div>
          )}

          {job.status === 'done' && job.cases_opened > 0 && (
            <div className="mt-3 flex gap-2">
              <button onClick={() => navigate('/cases?status=awaiting_owner')} className="btn-primary text-xs py-1.5">
                Review Cases <ExternalLink size={12} />
              </button>
              <button onClick={reset} className="btn-outline text-xs py-1.5">Scan another</button>
            </div>
          )}
          {job.status === 'done' && job.cases_opened === 0 && (
            <button onClick={reset} className="btn-outline text-xs py-1.5 mt-3">Scan another file</button>
          )}
        </div>
      )}

      {!job && (
        <form onSubmit={submit} className="card p-6 space-y-5">
          {/* File drop zone */}
          <div>
            <label className="label">File to scan</label>
            <div
              onClick={() => fileRef.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              className={`border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-all ${
                dragging ? 'border-brand-500 bg-brand-50 scale-[1.01]' :
                file ? 'border-brand-400 bg-brand-50' : 'border-slate-200 hover:border-brand-300 hover:bg-slate-50'
              }`}
            >
              <input ref={fileRef} type="file" accept="image/*,video/*" className="hidden" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              {file ? (
                <div>
                  {file.type.startsWith('video') ? (
                    <FileVideo size={28} className="mx-auto text-brand-500 mb-2" />
                  ) : (
                    <FileImage size={28} className="mx-auto text-brand-500 mb-2" />
                  )}
                  <p className="font-medium text-brand-700">{file.name}</p>
                  <p className="text-xs text-slate-500 mt-1">{(file.size / 1024).toFixed(0)} KB · {file.type}</p>
                  <button type="button" onClick={(e) => { e.stopPropagation(); setFile(null) }} className="text-xs text-slate-400 hover:text-red-500 mt-2 underline-offset-2 hover:underline">
                    Remove
                  </button>
                </div>
              ) : (
                <div>
                  <Upload size={28} className={`mx-auto mb-2 transition-colors ${dragging ? 'text-brand-500' : 'text-slate-400'}`} />
                  <p className="text-slate-600 font-medium">{dragging ? 'Drop it here' : 'Drag & drop a file, or click to select'}</p>
                  <p className="text-xs text-slate-400 mt-1">JPG, PNG, MP4, MOV, AVI, MKV supported</p>
                </div>
              )}
            </div>
          </div>

          {/* Platform */}
          <div>
            <label className="label">Platform</label>
            <div className="flex gap-2">
              {PLATFORMS.map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setPlatform(p)}
                  className={`px-4 py-2 rounded-lg border text-sm font-medium transition-all capitalize ${
                    platform === p ? 'border-brand-500 bg-brand-50 text-brand-700' : 'border-slate-200 text-slate-600 hover:border-slate-300'
                  }`}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>

          {/* Post URL */}
          <div>
            <label className="label">Post URL (optional)</label>
            <input className="input" value={contentUrl} onChange={(e) => setContentUrl(e.target.value)} placeholder={`https://www.${platform}.com/p/…`} />
            <p className="text-xs text-slate-400 mt-1">Helps track where the infringing content is hosted.</p>
          </div>

          <button type="submit" disabled={!file || busy} className="btn-primary w-full justify-center py-2.5">
            {busy ? <Loader size={16} className="animate-spin" /> : <><Upload size={16} /> Start Scan</>}
          </button>
        </form>
      )}
    </div>
  )
}
