import { NavLink, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { LayoutDashboard, Image, AlertTriangle, Upload, Shield, LogOut, ChevronRight, Lock, Globe, Bot, Database, Send } from 'lucide-react'
import { useAuth } from '../../contexts/AuthContext'
import { listCases } from '../../api/cases'
import { listAIUseRequests } from '../../api/aiRequests'
import { listUsageRequests } from '../../api/usageRequests'
import { getAgentStatus } from '../../api/agent'

export default function Sidebar() {
  const { user, setToken } = useAuth()
  const navigate = useNavigate()

  const { data: cases = [] } = useQuery({
    queryKey: ['cases', 'awaiting_owner'],
    queryFn: () => listCases('awaiting_owner'),
    refetchInterval: 10_000,
  })
  const { data: aiRequests = [] } = useQuery({
    queryKey: ['ai-use-requests'],
    queryFn: listAIUseRequests,
    refetchInterval: 15_000,
  })
  const { data: usageRequests = [] } = useQuery({
    queryKey: ['usage-requests'],
    queryFn: listUsageRequests,
    refetchInterval: 15_000,
  })
  const { data: agentStatus } = useQuery({
    queryKey: ['agent-status'],
    queryFn: getAgentStatus,
    refetchInterval: 10_000,
  })
  const pending = cases.length
  const aiPending = aiRequests.filter((r) => r.status === 'pending').length
  const usagePending = usageRequests.filter((r) => r.status === 'pending').length
  const isAdmin = user?.role === 'admin'

  const nav: { to: string; icon: typeof LayoutDashboard; label: string; badge: number; live?: boolean }[] = [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard', badge: 0 },
    { to: '/cases', icon: AlertTriangle, label: 'Cases', badge: pending },
    { to: '/originals', icon: Image, label: 'My Content', badge: 0 },
    { to: '/protect', icon: Lock, label: 'Protect & Post', badge: 0 },
    { to: '/usage-requests', icon: Send, label: 'Publish Requests', badge: usagePending },
    { to: '/ai-requests', icon: Bot, label: 'AI Requests', badge: aiPending },
    { to: '/agent', icon: Bot, label: 'Agent AI', badge: 0, live: agentStatus?.loop_running },
    { to: '/scan', icon: Upload, label: 'Scan Upload', badge: 0 },
    { to: '/partners', icon: Globe, label: 'Platform Partners', badge: 0 },
    ...(isAdmin ? [{ to: '/admin', icon: Database, label: 'Database & Content', badge: 0 }] : []),
  ]

  const logout = () => { setToken(null); navigate('/login') }

  return (
    <aside className="w-64 h-screen bg-slate-900 flex flex-col fixed left-0 top-0 z-30">
      {/* Logo */}
      <div className="flex items-center gap-3 px-5 py-5 border-b border-slate-800">
        <div className="w-8 h-8 bg-gradient-to-br from-brand-400 to-brand-600 rounded-lg flex items-center justify-center shadow-hover shadow-brand-900/40">
          <Shield size={18} className="text-white" />
        </div>
        <div>
          <div className="text-white font-semibold text-sm leading-none tracking-tight">LikenessGuard</div>
          <div className="text-slate-500 text-xs mt-0.5">Content Protection</div>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto">
        {nav.map(({ to, icon: Icon, label, badge, live }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `relative flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors duration-150 group ${
                isActive
                  ? 'bg-brand-600/90 text-white'
                  : 'text-slate-400 hover:text-white hover:bg-slate-800/80'
              }`
            }
          >
            {({ isActive }) => (
              <>
                {isActive && (
                  <span className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-full bg-white/80" />
                )}
                <Icon size={16} className="shrink-0 transition-transform group-hover:scale-110" />
                <span className="flex-1">{label}</span>
                {live && (
                  <span className="flex items-center gap-1 text-[10px] font-semibold text-emerald-400" title="Agent loop is running">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" /> LIVE
                  </span>
                )}
                {badge > 0 && (
                  <span className="bg-red-500 text-white text-xs font-bold rounded-full min-w-[18px] h-[18px] flex items-center justify-center px-1 shadow-soft animate-pulse">
                    {badge}
                  </span>
                )}
                {badge === 0 && !live && <ChevronRight size={14} className="opacity-0 group-hover:opacity-50 transition-opacity" />}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      {/* User + logout */}
      <div className="px-3 py-3 border-t border-slate-800">
        <div className="flex items-center gap-3 px-3 py-2 rounded-lg hover:bg-slate-800/60 transition-colors">
          <div className="w-7 h-7 bg-gradient-to-br from-brand-400 to-brand-600 rounded-full flex items-center justify-center text-white text-xs font-semibold shrink-0">
            {user?.full_name?.[0]?.toUpperCase() ?? '?'}
          </div>
          <div className="flex-1 min-w-0">
            <div className="text-white text-xs font-medium truncate">{user?.full_name}</div>
            <div className="text-slate-500 text-xs truncate">{user?.email}</div>
          </div>
          <button onClick={logout} className="text-slate-500 hover:text-red-400 transition-colors p-1 rounded" title="Log out">
            <LogOut size={14} />
          </button>
        </div>
      </div>
    </aside>
  )
}
