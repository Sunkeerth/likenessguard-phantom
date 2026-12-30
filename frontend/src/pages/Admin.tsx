import { useQuery } from '@tanstack/react-query'
import { Database, Users, Shield, FolderOpen, Bot, ScrollText, Server, HardDrive } from 'lucide-react'
import { getDBStats } from '../api/admin'
import { useAuth } from '../contexts/AuthContext'

function StatTile({ icon: Icon, label, value, color }: { icon: typeof Database; label: string; value: number | string; color: string }) {
  return (
    <div className="card p-5">
      <div className={`w-9 h-9 rounded-lg flex items-center justify-center mb-3 ${color}`}>
        <Icon size={17} />
      </div>
      <div className="stat-value text-2xl">{value}</div>
      <div className="text-xs text-slate-500 mt-0.5">{label}</div>
    </div>
  )
}

function Breakdown({ title, data, colors }: { title: string; data: Record<string, number>; colors: Record<string, string> }) {
  const total = Object.values(data).reduce((a, b) => a + b, 0) || 1
  return (
    <div className="card p-5">
      <h3 className="text-sm font-semibold text-slate-900 mb-4">{title}</h3>
      <div className="space-y-2.5">
        {Object.entries(data).map(([key, count]) => (
          <div key={key}>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-slate-600 capitalize">{key.replace(/_/g, ' ')}</span>
              <span className="font-medium text-slate-900">{count}</span>
            </div>
            <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
              <div className={`h-full rounded-full ${colors[key] ?? 'bg-slate-400'}`} style={{ width: `${(count / total) * 100}%` }} />
            </div>
          </div>
        ))}
        {Object.keys(data).length === 0 && <p className="text-xs text-slate-400">No data yet</p>}
      </div>
    </div>
  )
}

export default function Admin() {
  const { user } = useAuth()
  const { data: stats, isLoading, isError } = useQuery({
    queryKey: ['admin-stats'],
    queryFn: getDBStats,
    enabled: user?.role === 'admin',
    refetchInterval: 15_000,
  })

  if (user && user.role !== 'admin') {
    return (
      <div className="p-8">
        <div className="card p-10 text-center max-w-md mx-auto">
          <Shield size={32} className="mx-auto text-slate-300 mb-3" />
          <h2 className="font-semibold text-slate-800">Admins only</h2>
          <p className="text-sm text-slate-500 mt-1">Your account doesn't have access to the database overview.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="p-8 max-w-6xl">
      <div className="flex items-center gap-3 mb-8">
        <div className="w-11 h-11 bg-gradient-to-br from-slate-700 to-slate-900 rounded-xl flex items-center justify-center">
          <Database size={20} className="text-white" />
        </div>
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Database &amp; Content</h1>
          <p className="text-slate-500 mt-0.5 text-sm">Live counts across every table — admin-only, no row content exposed.</p>
        </div>
      </div>

      {isLoading ? (
        <div className="flex justify-center py-16"><div className="w-6 h-6 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" /></div>
      ) : isError || !stats ? (
        <div className="card p-10 text-center text-slate-400 text-sm">Could not load stats.</div>
      ) : (
        <>
          {/* Backends */}
          <div className="grid grid-cols-2 gap-4 mb-6">
            <div className="card p-4 flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-slate-100 flex items-center justify-center shrink-0"><Server size={16} className="text-slate-600" /></div>
              <div>
                <div className="text-xs text-slate-500">Relational database</div>
                <div className="text-sm font-semibold text-slate-900 capitalize">{stats.database_backend}</div>
              </div>
            </div>
            <div className="card p-4 flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-slate-100 flex items-center justify-center shrink-0"><HardDrive size={16} className="text-slate-600" /></div>
              <div>
                <div className="text-xs text-slate-500">Vector store (Qdrant)</div>
                <div className="text-sm font-semibold text-slate-900">{stats.vector_backend}</div>
              </div>
            </div>
          </div>

          {/* Core counts */}
          <div className="grid grid-cols-4 gap-4 mb-4">
            <StatTile icon={Users} label="Users" value={stats.users_total} color="bg-blue-50 text-blue-600" />
            <StatTile icon={FolderOpen} label="Protected originals" value={stats.originals_total} color="bg-emerald-50 text-emerald-600" />
            <StatTile icon={Shield} label="Cases" value={stats.cases_total} color="bg-amber-50 text-amber-600" />
            <StatTile icon={Bot} label="Agent runs" value={stats.agent_runs_total} color="bg-purple-50 text-purple-600" />
          </div>
          <div className="grid grid-cols-4 gap-4 mb-6">
            <StatTile icon={ScrollText} label="Scan jobs" value={stats.scan_jobs_total} color="bg-sky-50 text-sky-600" />
            <StatTile icon={ScrollText} label="Usage requests" value={stats.usage_requests_total} color="bg-rose-50 text-rose-600" />
            <StatTile icon={ScrollText} label="AI-use requests" value={stats.ai_use_requests_total} color="bg-indigo-50 text-indigo-600" />
            <StatTile icon={ScrollText} label="Audit log entries" value={stats.audit_log_entries} color="bg-slate-100 text-slate-600" />
          </div>

          {/* Vector store detail */}
          <div className="grid grid-cols-2 gap-4 mb-6">
            <StatTile icon={HardDrive} label="Face template vectors" value={stats.vector_face_templates ?? '—'} color="bg-blue-50 text-blue-600" />
            <StatTile icon={HardDrive} label="Content fingerprint vectors" value={stats.vector_content_frames ?? '—'} color="bg-emerald-50 text-emerald-600" />
          </div>

          {/* Breakdowns */}
          <div className="grid grid-cols-2 gap-4">
            <Breakdown
              title="Users by role"
              data={stats.users_by_role}
              colors={{ admin: 'bg-purple-500', reviewer: 'bg-blue-500', owner: 'bg-slate-400' }}
            />
            <Breakdown
              title="Cases by status"
              data={stats.cases_by_status}
              colors={{
                pending_review: 'bg-amber-500', awaiting_owner: 'bg-blue-500', allowed: 'bg-emerald-500',
                report_ready: 'bg-red-500', submitted: 'bg-purple-500', dismissed: 'bg-slate-400',
              }}
            />
          </div>

          <p className="text-xs text-slate-400 mt-6">Active API clients: {stats.api_clients_active} · Auto-refreshes every 15s.</p>
        </>
      )}
    </div>
  )
}
