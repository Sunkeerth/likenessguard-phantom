import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { AlertTriangle, Image, CheckCircle, Clock, ExternalLink, TrendingUp, Shield } from 'lucide-react'
import {
  AreaChart, Area, BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, Cell,
} from 'recharts'
import { listCases } from '../api/cases'
import { listOriginals } from '../api/originals'
import { StatusBadge, PlatformBadge } from '../components/ui/Badge'
import { useAuth } from '../contexts/AuthContext'
import type { Case } from '../types'

const PLATFORM_COLORS: Record<string, string> = {
  instagram: '#E1306C',
  youtube: '#FF0000',
  tiktok: '#010101',
  twitter: '#1DA1F2',
  facebook: '#1877F2',
  other: '#94A3B8',
}

function buildTimelineData(cases: Case[]) {
  const byDay: Record<string, number> = {}
  cases.forEach((c) => {
    const day = c.created_at.slice(0, 10)
    byDay[day] = (byDay[day] ?? 0) + 1
  })
  return Object.entries(byDay)
    .sort(([a], [b]) => a.localeCompare(b))
    .slice(-14)
    .map(([date, count]) => ({
      date: new Date(date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
      cases: count,
    }))
}

function buildPlatformData(cases: Case[]) {
  const byPlatform: Record<string, number> = {}
  cases.forEach((c) => { byPlatform[c.platform] = (byPlatform[c.platform] ?? 0) + 1 })
  return Object.entries(byPlatform)
    .sort(([, a], [, b]) => b - a)
    .map(([platform, count]) => ({ platform: platform.charAt(0).toUpperCase() + platform.slice(1), count, raw: platform }))
}

function buildSimilarityBuckets(cases: Case[]) {
  const buckets = [
    { range: '50–60%', min: 0.50, max: 0.60, count: 0 },
    { range: '60–70%', min: 0.60, max: 0.70, count: 0 },
    { range: '70–80%', min: 0.70, max: 0.80, count: 0 },
    { range: '80–90%', min: 0.80, max: 0.90, count: 0 },
    { range: '90–100%', min: 0.90, max: 1.01, count: 0 },
  ]
  cases.forEach((c) => {
    const b = buckets.find((b) => c.similarity >= b.min && c.similarity < b.max)
    if (b) b.count++
  })
  return buckets
}

export default function Dashboard() {
  const { user } = useAuth()
  const { data: cases = [] } = useQuery({ queryKey: ['cases'], queryFn: () => listCases(), refetchInterval: 8_000 })
  const { data: originals = [] } = useQuery({ queryKey: ['originals'], queryFn: listOriginals })

  const actionRequired = cases.filter((c) => c.status === 'awaiting_owner').length
  const resolved = cases.filter((c) => ['allowed', 'report_ready', 'submitted'].includes(c.status)).length
  const recent = [...cases].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 5)
  const aiModified = cases.filter((c) => c.is_modified).length
  const avgSimilarity = cases.length > 0 ? Math.round(cases.reduce((s, c) => s + c.similarity, 0) / cases.length * 100) : 0

  const timelineData = useMemo(() => buildTimelineData(cases), [cases])
  const platformData = useMemo(() => buildPlatformData(cases), [cases])
  const similarityData = useMemo(() => buildSimilarityBuckets(cases), [cases])

  const stats = [
    { label: 'Protected Content', value: originals.length, icon: Image, color: 'bg-blue-50 text-blue-600', border: 'border-blue-100' },
    { label: 'Action Required', value: actionRequired, icon: AlertTriangle, color: 'bg-amber-50 text-amber-600', border: 'border-amber-100', link: '/cases?status=awaiting_owner' },
    { label: 'Total Cases', value: cases.length, icon: TrendingUp, color: 'bg-brand-50 text-brand-600', border: 'border-brand-100', link: '/cases' },
    { label: 'Resolved', value: resolved, icon: CheckCircle, color: 'bg-emerald-50 text-emerald-600', border: 'border-emerald-100' },
  ]

  const hour = new Date().getHours()
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900 tracking-tight">{greeting}, {user?.full_name?.split(' ')[0]} 👋</h1>
        <p className="text-slate-500 mt-1">Here's what's happening with your content protection.</p>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-4 gap-4 mb-6">
        {stats.map(({ label, value, icon: Icon, color, border, link }) => (
          <div key={label} className={`card-hover p-5 border ${border ?? 'border-slate-200'}`}>
            <div className="flex items-center justify-between mb-3">
              <div className={`w-10 h-10 rounded-lg flex items-center justify-center ${color}`}>
                <Icon size={20} />
              </div>
              {link && <Link to={link} className="text-slate-400 hover:text-brand-600 transition-colors"><ExternalLink size={14} /></Link>}
            </div>
            <div className="stat-value text-3xl">{value}</div>
            <div className="text-sm text-slate-500 mt-0.5">{label}</div>
          </div>
        ))}
      </div>

      {/* Secondary metrics */}
      {cases.length > 0 && (
        <div className="grid grid-cols-3 gap-4 mb-6">
          <div className="card p-4 flex items-center gap-4">
            <div className="w-10 h-10 rounded-lg bg-purple-50 flex items-center justify-center shrink-0">
              <Shield size={18} className="text-purple-600" />
            </div>
            <div>
              <div className="stat-value text-xl">{aiModified}</div>
              <div className="text-xs text-slate-500">AI-modified detections</div>
            </div>
          </div>
          <div className="card p-4 flex items-center gap-4">
            <div className="w-10 h-10 rounded-lg bg-rose-50 flex items-center justify-center shrink-0">
              <TrendingUp size={18} className="text-rose-600" />
            </div>
            <div>
              <div className="stat-value text-xl">{avgSimilarity}%</div>
              <div className="text-xs text-slate-500">Avg. match confidence</div>
            </div>
          </div>
          <div className="card p-4 flex items-center gap-4">
            <div className="w-10 h-10 rounded-lg bg-sky-50 flex items-center justify-center shrink-0">
              <Image size={18} className="text-sky-600" />
            </div>
            <div>
              <div className="stat-value text-xl">{platformData.length}</div>
              <div className="text-xs text-slate-500">Platforms detected on</div>
            </div>
          </div>
        </div>
      )}

      {/* Action required banner */}
      {actionRequired > 0 && (
        <div className="mb-6 bg-amber-50 border border-amber-200 rounded-xl p-4 flex items-start gap-3">
          <AlertTriangle size={20} className="text-amber-500 mt-0.5 shrink-0" />
          <div className="flex-1">
            <p className="text-amber-800 font-medium text-sm">
              You have {actionRequired} case{actionRequired > 1 ? 's' : ''} waiting for your decision
            </p>
            <p className="text-amber-700 text-xs mt-0.5">Review and Allow or Block each usage of your content.</p>
          </div>
          <Link to="/cases?status=awaiting_owner" className="btn-outline border-amber-300 text-amber-700 hover:bg-amber-100 text-xs py-1.5 px-3">
            Review now
          </Link>
        </div>
      )}

      {/* Charts row */}
      {cases.length > 0 && (
        <div className="grid grid-cols-3 gap-4 mb-6">
          {/* Timeline */}
          <div className="card p-5 col-span-2">
            <h2 className="font-semibold text-slate-900 mb-4 text-sm">Cases detected (last 14 days)</h2>
            {timelineData.length > 0 ? (
              <ResponsiveContainer width="100%" height={160}>
                <AreaChart data={timelineData} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                  <defs>
                    <linearGradient id="caseGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#6366f1" stopOpacity={0.25} />
                      <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                  <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#94a3b8' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#94a3b8' }} />
                  <Tooltip
                    contentStyle={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 8, fontSize: 12 }}
                    formatter={(v) => [v ?? 0, 'Cases']}
                  />
                  <Area type="monotone" dataKey="cases" stroke="#6366f1" strokeWidth={2} fill="url(#caseGrad)" dot={{ r: 3, fill: '#6366f1' }} />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-40 flex items-center justify-center text-slate-400 text-sm">Not enough data yet</div>
            )}
          </div>

          {/* Platform breakdown */}
          <div className="card p-5">
            <h2 className="font-semibold text-slate-900 mb-4 text-sm">By platform</h2>
            {platformData.length > 0 ? (
              <ResponsiveContainer width="100%" height={160}>
                <BarChart data={platformData} layout="vertical" margin={{ top: 0, right: 8, bottom: 0, left: 0 }}>
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: '#94a3b8' }} />
                  <YAxis type="category" dataKey="platform" width={72} tick={{ fontSize: 11, fill: '#64748b' }} />
                  <Tooltip
                    contentStyle={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 8, fontSize: 12 }}
                    formatter={(v) => [v ?? 0, 'Cases']}
                  />
                  <Bar dataKey="count" radius={[0, 4, 4, 0]}>
                    {platformData.map((entry) => (
                      <Cell key={entry.raw} fill={PLATFORM_COLORS[entry.raw] ?? PLATFORM_COLORS.other} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-40 flex items-center justify-center text-slate-400 text-sm">No data</div>
            )}
          </div>
        </div>
      )}

      {/* Similarity distribution */}
      {cases.length >= 3 && (
        <div className="card p-5 mb-6">
          <h2 className="font-semibold text-slate-900 mb-4 text-sm">Match confidence distribution</h2>
          <ResponsiveContainer width="100%" height={120}>
            <BarChart data={similarityData} margin={{ top: 0, right: 8, bottom: 0, left: -20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
              <XAxis dataKey="range" tick={{ fontSize: 11, fill: '#94a3b8' }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#94a3b8' }} />
              <Tooltip
                contentStyle={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 8, fontSize: 12 }}
                formatter={(v) => [v ?? 0, 'Cases']}
              />
              <Bar dataKey="count" fill="#6366f1" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Recent cases */}
      <div className="card">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100">
          <h2 className="font-semibold text-slate-900">Recent Cases</h2>
          <Link to="/cases" className="text-sm text-brand-600 hover:text-brand-700 font-medium">View all</Link>
        </div>
        {recent.length === 0 ? (
          <div className="text-center py-16 text-slate-400">
            <Clock size={36} className="mx-auto mb-3 opacity-40" />
            <p className="text-sm">No cases yet. Upload a scan to detect usage.</p>
          </div>
        ) : (
          <div className="divide-y divide-slate-50">
            {recent.map((c) => (
              <Link key={c.id} to={`/cases/${c.id}`} className="flex items-center gap-4 px-6 py-4 hover:bg-slate-50 transition-colors">
                <div className="w-10 h-10 rounded-lg bg-slate-100 flex items-center justify-center shrink-0">
                  <AlertTriangle size={16} className="text-slate-500" />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-0.5">
                    <PlatformBadge platform={c.platform} />
                    <span className="text-xs text-slate-400">{c.case_type === 'content_reuse' ? 'Content Reuse' : 'Likeness'}</span>
                  </div>
                  <p className="text-sm text-slate-700 truncate">{c.content_url ?? 'No URL provided'}</p>
                  <p className="text-xs text-slate-400">{new Date(c.created_at).toLocaleDateString()}</p>
                </div>
                <div className="text-right shrink-0">
                  <StatusBadge status={c.status} />
                  <p className="text-xs text-slate-400 mt-1">{Math.round(c.similarity * 100)}% match</p>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
