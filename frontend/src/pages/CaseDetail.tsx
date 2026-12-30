import { useEffect, useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft, CheckCircle, XCircle, ExternalLink, AlertTriangle,
  Mail, Download, Info, Image as ImageIcon, ImageOff
} from 'lucide-react'
import toast from 'react-hot-toast'
import { getCase, decide, getEvidenceBlobUrl, downloadReport } from '../api/cases'
import { getErrorMessage } from '../api/errors'
import { StatusBadge, PlatformBadge, TypeBadge } from '../components/ui/Badge'
import type { Case } from '../types'

function DecisionModal({ caseData, onClose }: { caseData: Case; onClose: () => void }) {
  const [decision, setDecision] = useState<'allow' | 'block' | null>(null)
  const [note, setNote] = useState('')
  const [signature, setSignature] = useState('')
  const [declarationAccepted, setDeclarationAccepted] = useState(false)
  const [busy, setBusy] = useState(false)
  const qc = useQueryClient()
  const navigate = useNavigate()

  const canSubmit =
    !!decision &&
    (decision === 'allow' || (signature.trim().length >= 3 && declarationAccepted))

  const submit = async () => {
    if (!decision || !canSubmit) return
    setBusy(true)
    try {
      await decide(
        caseData.id,
        decision,
        note || undefined,
        decision === 'block' ? signature.trim() : undefined,
        decision === 'block' ? true : undefined,
      )
      qc.invalidateQueries({ queryKey: ['cases'] })
      toast.success(
        decision === 'allow'
          ? '✅ Usage allowed — confirmation email sent'
          : '🚫 Content blocked — takedown notice & email sent',
      )
      onClose()
      navigate('/cases')
    } catch (err: any) {
      toast.error(getErrorMessage(err, 'Decision failed'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="card w-full max-w-md p-6 max-h-[90vh] overflow-y-auto">
        <h3 className="text-lg font-semibold text-slate-900 mb-1">Make your decision</h3>
        <p className="text-slate-500 text-sm mb-5">
          Your decision will be sent to <strong>{caseData.platform}</strong> and you will receive an email confirmation.
        </p>

        <div className="grid grid-cols-2 gap-3 mb-5">
          <button
            onClick={() => setDecision('allow')}
            className={`p-4 rounded-xl border-2 text-left transition-all ${
              decision === 'allow' ? 'border-emerald-500 bg-emerald-50' : 'border-slate-200 hover:border-emerald-200'
            }`}
          >
            <CheckCircle size={20} className={decision === 'allow' ? 'text-emerald-600' : 'text-slate-400'} />
            <div className="mt-2 font-medium text-sm text-slate-900">Allow</div>
            <div className="text-xs text-slate-500 mt-0.5">Grant permission to use this content</div>
          </button>
          <button
            onClick={() => setDecision('block')}
            className={`p-4 rounded-xl border-2 text-left transition-all ${
              decision === 'block' ? 'border-red-500 bg-red-50' : 'border-slate-200 hover:border-red-200'
            }`}
          >
            <XCircle size={20} className={decision === 'block' ? 'text-red-600' : 'text-slate-400'} />
            <div className="mt-2 font-medium text-sm text-slate-900">Block</div>
            <div className="text-xs text-slate-500 mt-0.5">Issue takedown — content removed</div>
          </button>
        </div>

        {decision === 'block' && (
          <>
            <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg flex gap-2">
              <Info size={16} className="text-red-500 mt-0.5 shrink-0" />
              <p className="text-xs text-red-700">A DMCA takedown notice will be generated and an email will be sent to you and the platform. Your legal name is required as an e-signature.</p>
            </div>

            <div className="mb-4">
              <label className="label">Your full legal name <span className="text-red-500">*</span></label>
              <input
                type="text"
                className="input"
                value={signature}
                onChange={(e) => setSignature(e.target.value)}
                placeholder="e.g. Sunkeerth Yalpi"
              />
              <p className="text-xs text-slate-400 mt-1">This acts as your e-signature on the DMCA notice.</p>
            </div>

            <label className="flex items-start gap-3 mb-5 cursor-pointer group">
              <input
                type="checkbox"
                className="mt-0.5 w-4 h-4 rounded accent-red-600"
                checked={declarationAccepted}
                onChange={(e) => setDeclarationAccepted(e.target.checked)}
              />
              <span className="text-xs text-slate-600 group-hover:text-slate-900 transition-colors">
                I declare under penalty of perjury that I am the copyright owner or authorised to act on their behalf, and that the use of this content is not authorised by me, the copyright owner, or the law.
              </span>
            </label>
          </>
        )}

        {decision === 'allow' && (
          <div className="mb-4 p-3 bg-emerald-50 border border-emerald-200 rounded-lg flex gap-2">
            <Info size={16} className="text-emerald-600 mt-0.5 shrink-0" />
            <p className="text-xs text-emerald-700">An approval notification will be sent to the platform. You will receive an email confirmation of this decision.</p>
          </div>
        )}

        <div className="mb-5">
          <label className="label">Note (optional)</label>
          <textarea
            className="input resize-none"
            rows={2}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Add a note to accompany your decision…"
          />
        </div>

        <div className="flex gap-3">
          <button onClick={onClose} className="btn-outline flex-1 justify-center">Cancel</button>
          <button
            onClick={submit}
            disabled={!canSubmit || busy}
            className={`flex-1 justify-center ${decision === 'block' ? 'btn-danger' : 'btn-success'}`}
          >
            {busy ? (
              <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
            ) : decision === 'allow' ? (
              'Allow Content'
            ) : (
              'Block & Notify'
            )}
          </button>
        </div>
      </div>
    </div>
  )
}

export default function CaseDetail() {
  const { id } = useParams<{ id: string }>()
  const [showModal, setShowModal] = useState(false)
  const [evidenceUrl, setEvidenceUrl] = useState<string | null>(null)
  const [evidenceFailed, setEvidenceFailed] = useState(false)
  const [downloadingReport, setDownloadingReport] = useState(false)
  const { data: c, isLoading } = useQuery({ queryKey: ['case', id], queryFn: () => getCase(id!) })

  useEffect(() => {
    if (!c) return
    let revoke: string | null = null
    getEvidenceBlobUrl(c.id)
      .then((u) => { revoke = u; setEvidenceUrl(u) })
      .catch(() => setEvidenceFailed(true))
    return () => { if (revoke) URL.revokeObjectURL(revoke) }
  }, [c?.id])

  const downloadDmcaReport = async () => {
    if (!c) return
    setDownloadingReport(true)
    try {
      await downloadReport(c.id, `evidence-${c.id.slice(0, 8)}.pdf`)
    } catch (err: any) {
      toast.error(getErrorMessage(err, 'Report download failed'))
    } finally {
      setDownloadingReport(false)
    }
  }

  if (isLoading) return <div className="flex h-screen items-center justify-center"><div className="w-8 h-8 border-4 border-brand-500 border-t-transparent rounded-full animate-spin" /></div>
  if (!c) return <div className="p-8 text-slate-500">Case not found.</div>

  const canDecide = c.status === 'awaiting_owner'
  const isBlocked = c.status === 'report_ready' || c.status === 'submitted'

  return (
    <div className="p-8 max-w-4xl">
      {showModal && <DecisionModal caseData={c} onClose={() => setShowModal(false)} />}

      {/* Back + header */}
      <div className="mb-6">
        <Link to="/cases" className="btn-ghost px-0 text-slate-500 mb-3 inline-flex">
          <ArrowLeft size={16} /> Back to cases
        </Link>
        <div className="flex items-start justify-between">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <PlatformBadge platform={c.platform} />
              <TypeBadge type={c.case_type} />
              <StatusBadge status={c.status} />
            </div>
            <h1 className="text-2xl font-bold text-slate-900">Case {c.id.slice(0, 8).toUpperCase()}</h1>
            <p className="text-slate-500 text-sm mt-1">Detected {new Date(c.created_at).toLocaleString()}</p>
          </div>
          {canDecide && (
            <button onClick={() => setShowModal(true)} className="btn-primary">
              <AlertTriangle size={16} /> Make Decision
            </button>
          )}
        </div>
      </div>

      {/* Action required banner */}
      {canDecide && (
        <div className="mb-6 bg-amber-50 border border-amber-200 rounded-xl p-4 flex items-center gap-3">
          <Mail size={20} className="text-amber-500 shrink-0" />
          <div>
            <p className="text-amber-800 font-medium text-sm">Your action is required</p>
            <p className="text-amber-700 text-xs mt-0.5">
              Someone on <strong>{c.platform}</strong> posted content that matches your original. Choose to Allow or Block their usage. An email notification will be sent.
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-3 gap-4 mb-6">
        {/* Detection stats */}
        <div className="card p-4 col-span-3 md:col-span-1">
          <h3 className="text-xs font-medium text-slate-500 uppercase tracking-wider mb-3">Detection</h3>
          <div className="space-y-3">
            <Row label="Similarity" value={`${Math.round(c.similarity * 100)}%`} accent />
            <Row label="Matched frames" value={String(c.matched_frames)} />
            {c.modified_ratio != null && <Row label="Content changed" value={`${Math.round(c.modified_ratio * 100)}%`} />}
            {c.is_modified != null && <Row label="AI modified" value={c.is_modified ? 'Yes' : 'No'} />}
            {c.deepfake_score != null && <Row label="Deepfake score" value={`${Math.round(c.deepfake_score * 100)}%`} />}
          </div>
        </div>

        {/* Content info */}
        <div className="card p-4 col-span-3 md:col-span-2">
          <h3 className="text-xs font-medium text-slate-500 uppercase tracking-wider mb-3">Content Info</h3>
          <div className="space-y-3">
            <Row label="Platform" value={c.platform} />
            <Row label="Type" value={c.case_type === 'content_reuse' ? 'Content Reuse' : 'Likeness Match'} />
            {c.content_url && (
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-500">Infringing URL</span>
                <a href={c.content_url} target="_blank" rel="noopener noreferrer" className="text-sm text-brand-600 hover:text-brand-700 flex items-center gap-1 max-w-xs truncate">
                  View post <ExternalLink size={12} />
                </a>
              </div>
            )}
            {c.owner_decision && <Row label="Your decision" value={c.owner_decision.toUpperCase()} accent={c.owner_decision === 'block'} success={c.owner_decision === 'allow'} />}
            {c.owner_note && <Row label="Your note" value={c.owner_note} />}
            {c.review_note && <Row label="Reviewer note" value={c.review_note} />}
          </div>
        </div>
      </div>

      {/* Evidence */}
      <div className="card p-5 mb-4">
        <h3 className="text-sm font-semibold text-slate-900 mb-3 flex items-center gap-2">
          <ImageIcon size={16} className="text-slate-400" /> Evidence Frame
        </h3>
        <div className="bg-slate-100 rounded-lg overflow-hidden aspect-video flex items-center justify-center">
          {evidenceFailed ? (
            <div className="flex flex-col items-center gap-1.5 text-slate-400 text-sm">
              <ImageOff size={20} /> No evidence frame captured for this case
            </div>
          ) : evidenceUrl ? (
            <img src={evidenceUrl} alt="Evidence frame" className="max-h-64 object-contain" />
          ) : (
            <div className="w-10 h-10 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
          )}
        </div>
      </div>

      {/* Actions */}
      <div className="flex gap-3">
        {canDecide && (
          <>
            <button onClick={() => setShowModal(true)} className="btn-success">
              <CheckCircle size={16} /> Allow Usage
            </button>
            <button onClick={() => setShowModal(true)} className="btn-danger">
              <XCircle size={16} /> Block & Notify
            </button>
          </>
        )}
        {isBlocked && (
          <button onClick={downloadDmcaReport} disabled={downloadingReport} className="btn-outline">
            {downloadingReport ? <span className="w-4 h-4 border-2 border-slate-400 border-t-transparent rounded-full animate-spin" /> : <Download size={16} />}
            Download DMCA Report
          </button>
        )}
      </div>
    </div>
  )
}

function Row({ label, value, accent, success }: { label: string; value: string; accent?: boolean; success?: boolean }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-xs text-slate-500">{label}</span>
      <span className={`text-sm font-medium ${accent ? 'text-red-600' : success ? 'text-emerald-600' : 'text-slate-900'}`}>{value}</span>
    </div>
  )
}
