import { useEffect, useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { Send, CheckCircle, XCircle, Clock, ImageOff, ChevronDown, ChevronUp, AlertTriangle } from 'lucide-react'
import { listUsageRequests, decideUsageRequest, getUsageComparisonBlobUrl, type UsageRequest } from '../api/usageRequests'
import { PlatformBadge } from '../components/ui/Badge'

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

function ComparisonImage({ id }: { id: string }) {
  const [url, setUrl] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let revoke: string | null = null
    getUsageComparisonBlobUrl(id)
      .then((u) => { revoke = u; setUrl(u) })
      .catch(() => setFailed(true))
    return () => { if (revoke) URL.revokeObjectURL(revoke) }
  }, [id])

  if (failed) {
    return (
      <div className="flex items-center justify-center h-40 bg-slate-100 rounded-lg text-slate-400 text-xs gap-2">
        <ImageOff size={16} /> No comparison image available
      </div>
    )
  }
  if (!url) {
    return <div className="h-40 bg-slate-100 rounded-lg animate-pulse" />
  }
  return <img src={url} alt="Original vs. their upload, edits highlighted" className="w-full rounded-lg border border-slate-200" />
}

function RequestCard({ req }: { req: UsageRequest }) {
  const qc = useQueryClient()
  const [expanded, setExpanded] = useState(false)
  const [note, setNote] = useState('')

  const { mutate: decide, isPending } = useMutation({
    mutationFn: ({ approve, note }: { approve: boolean; note?: string }) =>
      decideUsageRequest(req.id, approve, note),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ['usage-requests'] })
      toast.success(updated.status === 'approved' ? 'Post allowed' : 'Post blocked')
    },
    onError: () => toast.error('Failed to submit decision'),
  })

  const isOpen = req.status === 'pending'
  const expiresAt = req.expires_at ? new Date(req.expires_at) : null

  return (
    <div className="card-hover overflow-hidden">
      <div className="flex items-start gap-4 p-5">
        <div className="w-10 h-10 bg-blue-50 rounded-lg flex items-center justify-center shrink-0">
          <Send size={18} className="text-blue-600" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="font-semibold text-slate-900 text-sm">@{req.uploader_handle}</span>
            <PlatformBadge platform={req.platform} />
            {req.is_modified && (
              <span className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium bg-orange-100 text-orange-700">
                <AlertTriangle size={10} /> Modified {req.modified_ratio != null ? `${Math.round(req.modified_ratio * 100)}%` : ''}
              </span>
            )}
            <span className={`inline-flex items-center gap-1.5 text-xs px-2.5 py-0.5 rounded-full font-medium ${STATUS_COLORS[req.status] ?? 'bg-slate-100 text-slate-600'}`}>
              <span className={`w-1.5 h-1.5 rounded-full ${STATUS_DOT[req.status] ?? 'bg-slate-400'}`} />
              {req.status}
            </span>
          </div>
          <div className="text-slate-500 text-xs mt-0.5">
            Wants to post your content &middot; detected via <span className="font-medium text-slate-700">{req.detected_by}</span>
          </div>
          <div className="text-slate-400 text-xs mt-0.5">
            {new Date(req.created_at).toLocaleString()}
            {expiresAt && isOpen && <span className="ml-2 text-amber-600">&middot; expires {expiresAt.toLocaleString()}</span>}
          </div>
        </div>
        <button onClick={() => setExpanded((x) => !x)} className="text-slate-400 hover:text-slate-700 transition-colors p-1 rounded">
          {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
        </button>
      </div>

      {expanded && (
        <div className="border-t border-slate-100 px-5 py-4 bg-slate-50 space-y-3">
          <div>
            <div className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1">What they're posting it as</div>
            <div className="text-sm text-slate-800 whitespace-pre-wrap">{req.intended_use}</div>
          </div>
          <div>
            <div className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1">Original vs. their upload</div>
            <ComparisonImage id={req.id} />
          </div>
          {req.owner_note && (
            <div>
              <div className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1">Your note</div>
              <div className="text-sm text-slate-700">{req.owner_note}</div>
            </div>
          )}
        </div>
      )}

      {isOpen && (
        <div className="border-t border-slate-100 px-5 py-4 space-y-3">
          <textarea
            rows={2}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Optional note (sent with your decision)"
            className="input resize-none"
          />
          <div className="flex gap-2">
            <button disabled={isPending} onClick={() => decide({ approve: true, note: note.trim() || undefined })} className="btn-success flex-1 justify-center">
              <CheckCircle size={15} /> Allow Post
            </button>
            <button disabled={isPending} onClick={() => decide({ approve: false, note: note.trim() || undefined })} className="btn-danger flex-1 justify-center">
              <XCircle size={15} /> Block Post
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

export default function UsageRequests() {
  const { data: requests = [], isLoading, isError } = useQuery({
    queryKey: ['usage-requests'],
    queryFn: listUsageRequests,
    refetchInterval: 15_000,
  })

  const pending = requests.filter((r) => r.status === 'pending')
  const resolved = requests.filter((r) => r.status !== 'pending')

  return (
    <div className="p-8 max-w-3xl">
      <div className="flex items-center gap-3 mb-6">
        <div className="w-10 h-10 bg-blue-50 rounded-xl flex items-center justify-center">
          <Send size={20} className="text-blue-700" />
        </div>
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Publish Requests</h1>
          <p className="text-sm text-slate-500 mt-0.5">People trying to post your protected content elsewhere</p>
        </div>
      </div>

      <div className="bg-blue-50 border border-blue-200 rounded-xl px-5 py-4 text-sm text-blue-900 mb-6">
        <div className="font-semibold mb-1 flex items-center gap-2">
          <Send size={15} /> How the publish gate works
        </div>
        <p className="text-blue-700 text-xs leading-relaxed">
          When a connected platform detects someone trying to upload your protected content — even a cropped,
          re-encoded or lightly edited copy — the upload is held until you decide. Allow lets it go live; Block
          stops it. No answer within the request window counts as a Block.
        </p>
      </div>

      {isLoading && (
        <div className="card flex flex-col items-center justify-center py-16 text-slate-400">
          <Clock size={28} className="mb-2 animate-pulse" /> Loading requests…
        </div>
      )}
      {isError && <div className="card text-center py-10 text-red-500 text-sm">Failed to load requests.</div>}

      {!isLoading && !isError && (
        <div className="space-y-6">
          {pending.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-sm font-semibold text-slate-700 uppercase tracking-wide flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-amber-400 inline-block animate-pulse" />
                Waiting for your decision ({pending.length})
              </h2>
              <div className="space-y-3">{pending.map((r) => <RequestCard key={r.id} req={r} />)}</div>
            </section>
          )}

          {resolved.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-sm font-semibold text-slate-700 uppercase tracking-wide">Past decisions ({resolved.length})</h2>
              <div className="space-y-3">{resolved.map((r) => <RequestCard key={r.id} req={r} />)}</div>
            </section>
          )}

          {requests.length === 0 && (
            <div className="card text-center py-20 text-slate-400">
              <Send size={40} className="mx-auto mb-3 opacity-30" />
              <div className="font-medium text-slate-500">No publish requests yet</div>
              <div className="text-sm mt-1">When someone tries to post your protected content, you'll see the request here.</div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
