import type { CaseStatus } from '../../types'

const styles: Record<string, string> = {
  pending_review: 'bg-amber-100 text-amber-700',
  awaiting_owner: 'bg-blue-100 text-blue-700',
  allowed: 'bg-emerald-100 text-emerald-700',
  report_ready: 'bg-red-100 text-red-700',
  submitted: 'bg-purple-100 text-purple-700',
  dismissed: 'bg-slate-100 text-slate-500',
}

const dotStyles: Record<string, string> = {
  pending_review: 'bg-amber-500',
  awaiting_owner: 'bg-blue-500',
  allowed: 'bg-emerald-500',
  report_ready: 'bg-red-500',
  submitted: 'bg-purple-500',
  dismissed: 'bg-slate-400',
}

const labels: Record<string, string> = {
  pending_review: 'Pending Review',
  awaiting_owner: 'Action Required',
  allowed: 'Allowed',
  report_ready: 'Blocked',
  submitted: 'Submitted',
  dismissed: 'Dismissed',
}

export function StatusBadge({ status }: { status: CaseStatus | string }) {
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium ${styles[status] ?? 'bg-slate-100 text-slate-600'}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${dotStyles[status] ?? 'bg-slate-400'} ${status === 'awaiting_owner' ? 'animate-pulse' : ''}`} />
      {labels[status] ?? status}
    </span>
  )
}

export function PlatformBadge({ platform }: { platform: string }) {
  const colors: Record<string, string> = {
    instagram: 'bg-pink-100 text-pink-700',
    youtube: 'bg-red-100 text-red-700',
    other: 'bg-slate-100 text-slate-600',
  }
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${colors[platform] ?? colors.other}`}>
      {platform}
    </span>
  )
}

export function TypeBadge({ type }: { type: string }) {
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${
      type === 'content_reuse' ? 'bg-orange-100 text-orange-700' : 'bg-violet-100 text-violet-700'
    }`}>
      {type === 'content_reuse' ? 'Content Reuse' : 'Likeness'}
    </span>
  )
}
