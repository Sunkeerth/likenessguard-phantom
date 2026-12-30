import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { Bot, CheckCircle, XCircle, Clock, ShieldAlert, ChevronDown, ChevronUp } from 'lucide-react'
import { listAIUseRequests, decideAIUseRequest, type AIUseRequest } from '../api/aiRequests'

const OP_LABELS: Record<string, string> = {
  modify: 'AI Modification',
  style_transfer: 'Style Transfer',
  face_swap: 'Face Swap',
  inpaint: 'Inpainting / Editing',
  training: 'AI Model Training',
  generation: 'AI Content Generation',
  other: 'AI Processing',
}

const STATUS_COLORS: Record<string, string> = {
  pending: 'bg-amber-100 text-amber-700',
  approved: 'bg-emerald-100 text-emerald-700',
  denied: 'bg-red-100 text-red-700',
  expired: 'bg-slate-100 text-slate-500',
}

const STATUS_DOT: Record<string, string> = {
  pending: 'bg-amber-500 animate-pulse',
  approved: 'bg-emerald-500',
  denied: 'bg-red-500',
  expired: 'bg-slate-400',
}

function RequestCard({ req }: { req: AIUseRequest }) {
  const qc = useQueryClient()
  const [expanded, setExpanded] = useState(false)
  const [note, setNote] = useState('')

  const { mutate: decide, isPending } = useMutation({
    mutationFn: ({ approve, note }: { approve: boolean; note?: string }) =>
      decideAIUseRequest(req.id, approve, note),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ['ai-use-requests'] })
      toast.success(updated.status === 'approved' ? 'AI use approved' : 'AI use blocked')
    },
    onError: () => toast.error('Failed to submit decision'),
  })

  const isOpen = req.status === 'pending'
  const expiresAt = req.expires_at ? new Date(req.expires_at) : null

  return (
    <div className="card-hover overflow-hidden">
      {/* Header */}
      <div className="flex items-start gap-4 p-5">
        <div className="w-10 h-10 bg-purple-50 rounded-lg flex items-center justify-center shrink-0">
          <Bot size={20} className="text-purple-600" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="font-semibold text-slate-900 text-sm">
              {OP_LABELS[req.operation] ?? req.operation}
            </span>
            <span className={`inline-flex items-center gap-1.5 text-xs px-2.5 py-0.5 rounded-full font-medium ${STATUS_COLORS[req.status] ?? 'bg-slate-100 text-slate-600'}`}>
              <span className={`w-1.5 h-1.5 rounded-full ${STATUS_DOT[req.status] ?? 'bg-slate-400'}`} />
              {req.status}
            </span>
          </div>
          <div className="text-slate-500 text-xs mt-0.5">
            Requested by <span className="font-medium text-slate-700">{req.requester_name}</span>
            {' · '}Detected via <span className="font-medium text-slate-700">{req.detected_by}</span>
          </div>
          <div className="text-slate-400 text-xs mt-0.5">
            {new Date(req.created_at).toLocaleString()}
            {expiresAt && isOpen && (
              <span className="ml-2 text-amber-600">
                · expires {expiresAt.toLocaleString()}
              </span>
            )}
          </div>
        </div>
        <button
          onClick={() => setExpanded((x) => !x)}
          className="text-slate-400 hover:text-slate-700 transition-colors p-1 rounded"
        >
          {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
        </button>
      </div>

      {/* Expandable details */}
      {expanded && (
        <div className="border-t border-slate-100 px-5 py-4 bg-slate-50 space-y-3">
          <div>
            <div className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1">
              What they want to do
            </div>
            <div className="text-sm text-slate-800 whitespace-pre-wrap">{req.purpose}</div>
          </div>
          {req.owner_note && (
            <div>
              <div className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1">
                Your note
              </div>
              <div className="text-sm text-slate-700">{req.owner_note}</div>
            </div>
          )}
        </div>
      )}

      {/* Actions — only for pending */}
      {isOpen && (
        <div className="border-t border-slate-100 px-5 py-4 space-y-3">
          <textarea
            rows={2}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Optional note to the AI tool (visible in callback)"
            className="input resize-none"
          />
          <div className="flex gap-2">
            <button
              disabled={isPending}
              onClick={() => decide({ approve: true, note: note.trim() || undefined })}
              className="btn-success flex-1 justify-center"
            >
              <CheckCircle size={15} />
              Allow AI Use
            </button>
            <button
              disabled={isPending}
              onClick={() => decide({ approve: false, note: note.trim() || undefined })}
              className="btn-danger flex-1 justify-center"
            >
              <XCircle size={15} />
              Block AI Use
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

export default function AIRequests() {
  const { data: requests = [], isLoading, isError } = useQuery({
    queryKey: ['ai-use-requests'],
    queryFn: listAIUseRequests,
    refetchInterval: 15_000,
  })

  const pending = requests.filter((r) => r.status === 'pending')
  const resolved = requests.filter((r) => r.status !== 'pending')
  const approvedCount = requests.filter((r) => r.status === 'approved').length
  const deniedCount = requests.filter((r) => r.status === 'denied').length

  return (
    <div className="p-8 max-w-3xl">
      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-4 mb-6">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 bg-purple-50 rounded-xl flex items-center justify-center">
            <ShieldAlert size={20} className="text-purple-700" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-900 tracking-tight">AI Usage Requests</h1>
            <p className="text-sm text-slate-500 mt-0.5">AI tools requesting permission to use your protected content</p>
          </div>
        </div>
        {requests.length > 0 && (
          <div className="flex items-center gap-2">
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-700 text-xs font-medium">
              <span className="w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse" /> {pending.length} pending
            </div>
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-medium">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" /> {approvedCount} approved
            </div>
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs font-medium">
              <span className="w-1.5 h-1.5 rounded-full bg-red-500" /> {deniedCount} denied
            </div>
          </div>
        )}
      </div>

      {/* How it works callout */}
      <div className="bg-purple-50 border border-purple-200 rounded-xl px-5 py-4 text-sm text-purple-900 mb-6">
        <div className="font-semibold mb-1 flex items-center gap-2">
          <Bot size={15} /> How AI content protection works
        </div>
        <p className="text-purple-700 text-xs leading-relaxed">
          When an AI tool (face-swap, style transfer, inpainting, training pipeline, etc.) detects that content
          contains your protected original, it is automatically <strong>blocked</strong> until you approve.
          The tool sends you this request; you Allow or Block. No answer within 72 hours = automatic Block.
        </p>
      </div>

      {isLoading && (
        <div className="card flex flex-col items-center justify-center py-16 text-slate-400">
          <Clock size={28} className="mb-2 animate-pulse" />
          Loading requests…
        </div>
      )}
      {isError && (
        <div className="card text-center py-10 text-red-500 text-sm">Failed to load requests.</div>
      )}

      {!isLoading && !isError && (
        <div className="space-y-6">
          {/* Pending section */}
          {pending.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-sm font-semibold text-slate-700 uppercase tracking-wide flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-amber-400 inline-block animate-pulse" />
                Waiting for your decision ({pending.length})
              </h2>
              <div className="space-y-3">
                {pending.map((r) => <RequestCard key={r.id} req={r} />)}
              </div>
            </section>
          )}

          {/* Resolved section */}
          {resolved.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-sm font-semibold text-slate-700 uppercase tracking-wide">
                Past decisions ({resolved.length})
              </h2>
              <div className="space-y-3">
                {resolved.map((r) => <RequestCard key={r.id} req={r} />)}
              </div>
            </section>
          )}

          {requests.length === 0 && (
            <div className="card text-center py-20 text-slate-400">
              <Bot size={40} className="mx-auto mb-3 opacity-30" />
              <div className="font-medium text-slate-500">No AI use requests yet</div>
              <div className="text-sm mt-1">
                When an AI tool tries to use your protected content, you'll see the request here.
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
