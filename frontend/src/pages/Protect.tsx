import { useState, useRef } from 'react'
import type { FormEvent } from 'react'
import {
  Upload, Shield, Download, CheckCircle, Zap, Eye, Lock, Sparkles,
  Info, FileImage, PlayCircle,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { protectContent, protectFromYouTube, downloadProtectedFile, type ProtectedContent } from '../api/protect'
import { getErrorMessage } from '../api/errors'

function FeatureRow({ icon: Icon, title, desc, color }: { icon: any; title: string; desc: string; color: string }) {
  return (
    <div className="flex gap-3">
      <div className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${color}`}>
        <Icon size={15} />
      </div>
      <div>
        <div className="text-sm font-medium text-slate-900">{title}</div>
        <div className="text-xs text-slate-500 mt-0.5">{desc}</div>
      </div>
    </div>
  )
}

export default function Protect() {
  const [tab, setTab] = useState<'upload' | 'youtube'>('upload')
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [handle, setHandle] = useState('')
  const [url, setUrl] = useState('')
  const [cloak, setCloak] = useState(false)
  const [ytUrl, setYtUrl] = useState('https://youtu.be/tuB-H3XR9lc')
  const [ytHandle, setYtHandle] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<ProtectedContent | null>(null)
  const [downloading, setDownloading] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  const isImage = file?.type.startsWith('image/') ?? false

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!file) return
    setBusy(true)
    try {
      const r = await protectContent(file, title, cloak, url || undefined, handle || undefined)
      setResult(r)
      toast.success('Content protected! Download the protected file and post it.')
    } catch (err: any) {
      toast.error(getErrorMessage(err, 'Protection failed'))
    } finally {
      setBusy(false)
    }
  }

  const submitYouTube = async (e: FormEvent) => {
    e.preventDefault()
    if (!ytUrl) return
    setBusy(true)
    try {
      const r = await protectFromYouTube(ytUrl, undefined, ytHandle || undefined)
      setResult(r)
      toast.success('YouTube video protected! Download and re-post the protected file.')
    } catch (err: any) {
      toast.error(getErrorMessage(err, 'YouTube import failed — check the URL and try again'))
    } finally {
      setBusy(false)
    }
  }

  const download = async () => {
    if (!result) return
    setDownloading(true)
    try {
      await downloadProtectedFile(result.id, `${result.title}-protected`)
    } catch {
      toast.error('Download failed — try again from My Content')
    } finally {
      setDownloading(false)
    }
  }

  const reset = () => {
    setResult(null); setFile(null); setTitle(''); setHandle(''); setUrl(''); setCloak(false)
    setYtUrl(''); setYtHandle('')
  }

  if (result) {
    return (
      <div className="p-8 max-w-2xl">
        <div className="card p-8 text-center mb-6">
          <div className="w-16 h-16 bg-emerald-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <CheckCircle size={32} className="text-emerald-600" />
          </div>
          <h2 className="text-xl font-bold text-slate-900 mb-1">Content is protected!</h2>
          <p className="text-slate-500 text-sm">Post the protected file (not your original). Every copy will carry your ownership mark.</p>
        </div>

        <div className="card p-6 mb-4 space-y-3">
          <div className="flex justify-between text-sm">
            <span className="text-slate-500">Title</span>
            <span className="font-medium text-slate-900">{result.title}</span>
          </div>
          <div className="flex justify-between text-sm">
            <span className="text-slate-500">Type</span>
            <span className="font-medium text-slate-900">{result.media_type}</span>
          </div>
          <div className="flex justify-between text-sm">
            <span className="text-slate-500">Watermark ID</span>
            <code className="text-xs bg-slate-100 px-2 py-0.5 rounded text-slate-700">{result.mark_id}</code>
          </div>
          <div className="flex justify-between text-sm">
            <span className="text-slate-500">Anti-AI cloak</span>
            <span className={`font-medium ${result.cloaked ? 'text-purple-600' : 'text-slate-400'}`}>
              {result.cloaked ? '✓ Applied' : 'Not applied'}
            </span>
          </div>
        </div>

        <div className="flex gap-3">
          <button
            onClick={download}
            disabled={downloading}
            className="btn-primary flex-1 justify-center text-sm"
          >
            {downloading ? (
              <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
            ) : (
              <Download size={16} />
            )}
            {downloading ? 'Preparing download…' : 'Download Protected File'}
          </button>
          <button onClick={reset} className="btn-outline flex-1 justify-center text-sm">
            Protect another file
          </button>
        </div>

        <div className="mt-4 p-3 bg-amber-50 border border-amber-200 rounded-lg flex gap-2">
          <Info size={15} className="text-amber-500 mt-0.5 shrink-0" />
          <p className="text-xs text-amber-700">
            <strong>Important:</strong> Post the downloaded protected file — not your original. The protected version looks identical but carries an invisible watermark. Any AI-modified repost of it will be automatically detected. Didn't download it now? It's never lost — grab it anytime from <strong>My Content</strong>.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="p-8 max-w-4xl">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900">Protect Content</h1>
        <p className="text-slate-500 mt-1">Watermark your content before posting so AI-modified copies are automatically detected.</p>
      </div>

      {/* Source tabs */}
      <div className="flex gap-1 mb-6 bg-slate-100 p-1 rounded-lg w-fit">
        <button
          onClick={() => setTab('upload')}
          className={`px-4 py-1.5 rounded-md text-sm font-medium transition-colors flex items-center gap-1.5 ${tab === 'upload' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}
        >
          <Upload size={13} /> Upload file
        </button>
        <button
          onClick={() => setTab('youtube')}
          className={`px-4 py-1.5 rounded-md text-sm font-medium transition-colors flex items-center gap-1.5 ${tab === 'youtube' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}
        >
          <PlayCircle size={13} /> Import from YouTube
        </button>
      </div>

      <div className="grid grid-cols-5 gap-6">
        {/* Form */}
        <div className="col-span-3">
          {tab === 'youtube' ? (
            <form onSubmit={submitYouTube} className="card p-6 space-y-4">
              <div className="flex items-start gap-3 p-3 bg-red-50 border border-red-200 rounded-lg">
                <PlayCircle size={18} className="text-red-500 mt-0.5 shrink-0" />
                <div>
                  <div className="text-sm font-semibold text-red-800">Import your own YouTube video</div>
                  <div className="text-xs text-red-600 mt-0.5">Only import content you own. The system downloads it, watermarks it, and fingerprints both the visuals <strong>and the audio track</strong> — so even if someone reuploads with different visuals, the song is still detected.</div>
                </div>
              </div>

              <div>
                <label className="label">Your YouTube video URL <span className="text-red-500">*</span></label>
                <input
                  className="input"
                  required
                  value={ytUrl}
                  onChange={(e) => setYtUrl(e.target.value)}
                  placeholder="https://youtu.be/..."
                />
                <p className="text-xs text-slate-400 mt-1">Must be a public video you own. Private videos are not supported.</p>
              </div>

              <div>
                <label className="label">Your channel handle (optional)</label>
                <input
                  className="input"
                  value={ytHandle}
                  onChange={(e) => setYtHandle(e.target.value)}
                  placeholder="@YourChannel"
                />
              </div>

              <button type="submit" disabled={!ytUrl || busy} className="btn-primary w-full justify-center py-3">
                {busy ? (
                  <><span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" /> Downloading &amp; protecting… (may take 1–2 min)</>
                ) : (
                  <><Shield size={16} /> Import &amp; Protect from YouTube</>
                )}
              </button>
            </form>
          ) : (
          <form onSubmit={submit} className="card p-6 space-y-4">
            {/* File drop */}
            <div>
              <label className="label">Your original file</label>
              <div
                onClick={() => fileRef.current?.click()}
                className={`border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-colors ${
                  file ? 'border-brand-400 bg-brand-50' : 'border-slate-200 hover:border-brand-300 hover:bg-slate-50'
                }`}
              >
                <input
                  ref={fileRef}
                  type="file"
                  accept="image/*,video/*"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0] ?? null
                    setFile(f)
                    if (f && !title) setTitle(f.name.replace(/\.[^.]+$/, ''))
                  }}
                />
                {file ? (
                  <>
                    <FileImage size={24} className="mx-auto text-brand-500 mb-2" />
                    <p className="text-sm font-medium text-brand-700">{file.name}</p>
                    <p className="text-xs text-slate-500">{(file.size / 1024).toFixed(0)} KB · click to change</p>
                  </>
                ) : (
                  <>
                    <Upload size={24} className="mx-auto text-slate-400 mb-2" />
                    <p className="text-sm text-slate-600 font-medium">Click to select image or video</p>
                    <p className="text-xs text-slate-400 mt-1">JPG, PNG, MP4, MOV — up to 200 MB</p>
                  </>
                )}
              </div>
            </div>

            <div>
              <label className="label">Title <span className="text-red-500">*</span></label>
              <input
                className="input"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. My Instagram reel — Nov 2026"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label">Your handle (optional)</label>
                <input
                  className="input"
                  value={handle}
                  onChange={(e) => setHandle(e.target.value)}
                  placeholder="@yourhandle"
                />
              </div>
              <div>
                <label className="label">Post URL (optional)</label>
                <input
                  className="input"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  placeholder="https://instagram.com/p/…"
                />
              </div>
            </div>

            {/* Cloak toggle */}
            <div className={`rounded-xl border-2 p-4 transition-colors ${
              cloak ? 'border-purple-300 bg-purple-50' : 'border-slate-200'
            }`}>
              <label className="flex items-start gap-3 cursor-pointer">
                <div className="relative mt-0.5">
                  <input
                    type="checkbox"
                    className="sr-only"
                    checked={cloak}
                    onChange={(e) => setCloak(e.target.checked)}
                    disabled={!isImage}
                  />
                  <div
                    className={`w-9 h-5 rounded-full transition-colors ${
                      cloak ? 'bg-purple-500' : isImage ? 'bg-slate-200' : 'bg-slate-100'
                    }`}
                    onClick={() => isImage && setCloak((v) => !v)}
                  >
                    <div className={`w-4 h-4 bg-white rounded-full shadow transition-transform mt-0.5 mx-0.5 ${cloak ? 'translate-x-4' : 'translate-x-0'}`} />
                  </div>
                </div>
                <div>
                  <div className={`text-sm font-semibold flex items-center gap-1.5 ${cloak ? 'text-purple-800' : isImage ? 'text-slate-800' : 'text-slate-400'}`}>
                    <Sparkles size={14} /> Add Anti-AI Cloak
                    {!isImage && <span className="text-xs font-normal ml-1">(images only)</span>}
                  </div>
                  <p className={`text-xs mt-0.5 ${cloak ? 'text-purple-700' : 'text-slate-500'}`}>
                    Adds imperceptible pixel-level noise that confuses AI image models. AI training on your content will produce distorted results. Invisible to humans.
                  </p>
                </div>
              </label>
            </div>

            <button type="submit" disabled={!file || !title || busy} className="btn-primary w-full justify-center py-3">
              {busy ? (
                <><span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" /> Processing…</>
              ) : (
                <><Shield size={16} /> Protect & Generate Watermark</>
              )}
            </button>
          </form>
          )}
        </div>

        {/* Sidebar info */}
        <div className="col-span-2 space-y-4">
          <div className="card p-5">
            <h3 className="text-sm font-semibold text-slate-900 mb-4">What protection is applied</h3>
            <div className="space-y-4">
              <FeatureRow
                icon={Eye}
                title="Invisible watermark"
                desc="DWT-DCT-SVD embed — survives JPEG recompression, resizing and re-encoding"
                color="bg-blue-50 text-blue-600"
              />
              <FeatureRow
                icon={Lock}
                title="pHash fingerprint"
                desc="64-bit perceptual hash — catches even heavy AI edits (hue shift, deepfake)"
                color="bg-indigo-50 text-indigo-600"
              />
              <FeatureRow
                icon={Shield}
                title="Signed certificate"
                desc="Ed25519 ownership manifest — cryptographic proof of when you registered"
                color="bg-emerald-50 text-emerald-600"
              />
              <FeatureRow
                icon={Sparkles}
                title="Anti-AI cloak (opt-in)"
                desc="Adversarial perturbation — same tech as MIT PhotoGuard & U Chicago Glaze"
                color="bg-purple-50 text-purple-600"
              />
            </div>
          </div>

          <div className="card p-5 bg-slate-50">
            <h3 className="text-sm font-semibold text-slate-900 mb-2 flex items-center gap-1.5"><Zap size={14} className="text-amber-500" /> How to use</h3>
            <ol className="text-xs text-slate-600 space-y-2">
              <li className="flex gap-2"><span className="text-brand-600 font-bold shrink-0">1.</span> Upload your original file here</li>
              <li className="flex gap-2"><span className="text-brand-600 font-bold shrink-0">2.</span> Download the protected version</li>
              <li className="flex gap-2"><span className="text-brand-600 font-bold shrink-0">3.</span> Post the protected file on Instagram / YouTube (not the original)</li>
              <li className="flex gap-2"><span className="text-brand-600 font-bold shrink-0">4.</span> Any AI-edited re-upload anywhere will be detected automatically</li>
            </ol>
          </div>
        </div>
      </div>
    </div>
  )
}
