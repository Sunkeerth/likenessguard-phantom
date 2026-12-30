import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ChevronRight, AlertTriangle, Search, Filter } from 'lucide-react'
import { listCases } from '../api/cases'
import { StatusBadge, PlatformBadge, TypeBadge } from '../components/ui/Badge'

const STATUS_FILTERS = [
  { value: '', label: 'All Cases' },
  { value: 'awaiting_owner', label: 'Action Required' },
  { value: 'allowed', label: 'Allowed' },
  { value: 'report_ready', label: 'Blocked' },
  { value: 'submitted', label: 'Submitted' },
]

export default function Cases() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [status, setStatus] = useState(params.get('status') ?? '')
  const [search, setSearch] = useState('')

  const { data: cases = [], isLoading } = useQuery({
    queryKey: ['cases', status],
    queryFn: () => listCases(status || undefined),
  })

  const filtered = cases.filter((c) =>
    !search || c.content_url?.toLowerCase().includes(search.toLowerCase()) || c.platform.includes(search.toLowerCase())
  )

  const awaitingCount = cases.filter((c) => c.status === 'awaiting_owner').length
  const allowedCount = cases.filter((c) => c.status === 'allowed').length
  const blockedCount = cases.filter((c) => c.status === 'report_ready' || c.status === 'submitted').length

  return (
    <div className="p-8">
      <div className="flex items-start justify-between flex-wrap gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Cases</h1>
          <p className="text-slate-500 mt-1">Review every detected usage of your content and take action.</p>
        </div>
        {cases.length > 0 && (
          <div className="flex items-center gap-2">
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-700 text-xs font-medium">
              <span className="w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse" /> {awaitingCount} awaiting you
            </div>
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-medium">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" /> {allowedCount} allowed
            </div>
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs font-medium">
              <span className="w-1.5 h-1.5 rounded-full bg-red-500" /> {blockedCount} blocked
            </div>
          </div>
        )}
      </div>

      {/* Filters */}
      <div className="flex items-center gap-3 mb-6">
        <div className="relative flex-1 max-w-xs">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input className="input pl-9" placeholder="Search by URL or platform…" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div className="flex items-center gap-1 p-1 bg-white border border-slate-200 rounded-lg shadow-soft">
          <Filter size={14} className="text-slate-400 ml-2" />
          {STATUS_FILTERS.map(({ value, label }) => (
            <button
              key={value}
              onClick={() => setStatus(value)}
              className={`px-3 py-1.5 rounded-md text-xs font-medium transition-all duration-150 ${status === value ? 'bg-brand-600 text-white shadow-soft' : 'text-slate-600 hover:bg-slate-100'}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Table */}
      <div className="card overflow-hidden">
        {isLoading ? (
          <div className="flex justify-center py-16"><div className="w-6 h-6 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" /></div>
        ) : filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-slate-400">
            <div className="w-14 h-14 rounded-full bg-slate-100 flex items-center justify-center mb-3">
              <AlertTriangle size={24} className="text-slate-400" />
            </div>
            <p className="text-sm font-medium text-slate-500">No cases found</p>
            <p className="text-xs mt-1 max-w-xs text-center">{search || status ? 'Try a different search term or filter.' : "Nothing to review yet — we'll alert you the moment a match is detected."}</p>
          </div>
        ) : (
          <table className="w-full">
            <thead>
              <tr className="bg-slate-50 text-left">
                <th className="px-6 py-3 text-xs font-medium text-slate-500 uppercase tracking-wider">Platform</th>
                <th className="px-6 py-3 text-xs font-medium text-slate-500 uppercase tracking-wider">Type</th>
                <th className="px-6 py-3 text-xs font-medium text-slate-500 uppercase tracking-wider">URL</th>
                <th className="px-6 py-3 text-xs font-medium text-slate-500 uppercase tracking-wider">Match</th>
                <th className="px-6 py-3 text-xs font-medium text-slate-500 uppercase tracking-wider">Status</th>
                <th className="px-6 py-3 text-xs font-medium text-slate-500 uppercase tracking-wider">Date</th>
                <th className="px-6 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((c) => (
                <tr key={c.id} className="hover:bg-slate-50 transition-colors cursor-pointer group" onClick={() => navigate(`/cases/${c.id}`)}>
                  <td className="px-6 py-4"><PlatformBadge platform={c.platform} /></td>
                  <td className="px-6 py-4"><TypeBadge type={c.case_type} /></td>
                  <td className="px-6 py-4">
                    <span className="text-sm text-slate-700 max-w-xs truncate block">
                      {c.content_url ?? '—'}
                    </span>
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex items-center gap-2">
                      <div className="w-16 bg-slate-200 rounded-full h-1.5">
                        <div className="bg-brand-500 h-1.5 rounded-full" style={{ width: `${Math.round(c.similarity * 100)}%` }} />
                      </div>
                      <span className="text-xs text-slate-600">{Math.round(c.similarity * 100)}%</span>
                    </div>
                  </td>
                  <td className="px-6 py-4"><StatusBadge status={c.status} /></td>
                  <td className="px-6 py-4 text-xs text-slate-500">{new Date(c.created_at).toLocaleDateString()}</td>
                  <td className="px-6 py-4">
                    <ChevronRight size={16} className="text-slate-300 group-hover:text-brand-600 group-hover:translate-x-0.5 transition-all" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
