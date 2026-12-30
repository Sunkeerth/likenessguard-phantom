import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  Bot, Play, Square, RefreshCw, Zap, CheckCircle2, XCircle, SkipForward,
  Clock, Settings, ChevronDown, ChevronRight, Activity,
} from 'lucide-react'
import toast from 'react-hot-toast'
import {
  getAgentStatus, triggerAgentRun, listAgentRuns, listAgentTasks,
  getAgentConfig, updateAgentConfig, startAgentLoop, stopAgentLoop,
} from '../api/agent'
import { getErrorMessage } from '../api/errors'
import { useAuth } from '../contexts/AuthContext'
import AgentLiveFeed from '../components/ui/AgentLiveFeed'
import AgentArchitectureDiagram from '../components/ui/AgentArchitectureDiagram'

const RUN_STYLES: Record<string, string> = {
  running: 'bg-blue-100 text-blue-700',
  completed: 'bg-emerald-100 text-emerald-700',
  failed: 'bg-red-100 text-red-700',
}

const TASK_ICON: Record<string, typeof CheckCircle2> = {
  resolved: CheckCircle2,
  skipped: SkipForward,
  failed: XCircle,
  running: Clock,
  pending: Clock,
}

const TASK_COLOR: Record<string, string> = {
  resolved: 'text-emerald-500',
  skipped: 'text-slate-400',
  failed: 'text-red-500',
  running: 'text-blue-500',
  pending: 'text-slate-400',
}

const TASK_LABEL: Record<string, string> = {
  review_case: 'Review case',
  auto_deny_usage: 'Auto-deny usage request',
  regenerate_phantom: 'Regenerate PHANTOM cert',
  health_check: 'Health check',
}

function timeAgo(iso: string) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 60) return `${Math.round(s)}s ago`
  if (s < 3600) return `${Math.round(s / 60)}m ago`
  if (s < 86400) return `${Math.round(s / 3600)}h ago`
  return `${Math.round(s / 86400)}d ago`
}

function TaskRow({ task }: { task: import('../api/agent').AgentTask }) {
  const [open, setOpen] = useState(false)
  const Icon = TASK_ICON[task.status] ?? Clock
  return (
    <div className="border-b border-slate-50 last:border-0">
      <button onClick={() => setOpen((v) => !v)} className="w-full flex items-center gap-3 px-5 py-3 text-left hover:bg-slate-50 transition-colors">
        <Icon size={16} className={`shrink-0 ${TASK_COLOR[task.status] ?? 'text-slate-400'}`} />
        <div className="flex-1 min-w-0">
          <div className="text-sm text-slate-800 truncate">{TASK_LABEL[task.task_type] ?? task.task_type}</div>
          <div className="text-xs text-slate-400">{task.entity_type} · {task.entity_id.slice(0, 8)} · {timeAgo(task.created_at)}</div>
        </div>
        {task.confidence != null && (
          <span className="text-xs font-medium text-slate-500 shrink-0 tabular-nums">{Math.round(task.confidence * 100)}%</span>
        )}
        {open ? <ChevronDown size={14} className="text-slate-400 shrink-0" /> : <ChevronRight size={14} className="text-slate-400 shrink-0" />}
      </button>
      {open && (task.reasoning || task.action_taken) && (
        <div className="px-5 pb-3 -mt-1 pl-11">
          {task.reasoning && (
            <div className="text-xs bg-slate-50 border border-slate-100 rounded-lg p-3 text-slate-600 italic">
              "{task.reasoning}"
            </div>
          )}
          {task.action_taken && <div className="text-xs text-slate-500 mt-1.5">Action: {task.action_taken}</div>}
        </div>
      )}
    </div>
  )
}

export default function Agent() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const qc = useQueryClient()
  const [showConfig, setShowConfig] = useState(false)

  const { data: status } = useQuery({ queryKey: ['agent-status'], queryFn: getAgentStatus, refetchInterval: 5_000 })
  const { data: runs = [] } = useQuery({ queryKey: ['agent-runs'], queryFn: () => listAgentRuns(10), refetchInterval: 8_000 })
  const { data: tasks = [] } = useQuery({ queryKey: ['agent-tasks'], queryFn: () => listAgentTasks(20), refetchInterval: 8_000 })
  const { data: config } = useQuery({ queryKey: ['agent-config'], queryFn: getAgentConfig, enabled: isAdmin })

  const runMut = useMutation({
    mutationFn: triggerAgentRun,
    onSuccess: () => {
      toast.success('Agent run started')
      qc.invalidateQueries({ queryKey: ['agent-status'] })
      qc.invalidateQueries({ queryKey: ['agent-runs'] })
      qc.invalidateQueries({ queryKey: ['agent-tasks'] })
    },
    onError: (err) => toast.error(getErrorMessage(err, 'Could not start a run')),
  })

  const toggleLoopMut = useMutation({
    mutationFn: () => (status?.loop_running ? stopAgentLoop() : startAgentLoop()),
    onSuccess: () => {
      toast.success(status?.loop_running ? 'Background loop stopped' : 'Background loop started')
      qc.invalidateQueries({ queryKey: ['agent-status'] })
    },
    onError: (err) => toast.error(getErrorMessage(err, 'Admins only')),
  })

  const configMut = useMutation({
    mutationFn: updateAgentConfig,
    onSuccess: () => {
      toast.success('Configuration updated')
      qc.invalidateQueries({ queryKey: ['agent-config'] })
    },
    onError: (err) => toast.error(getErrorMessage(err, 'Could not update configuration')),
  })

  const live = status?.loop_running ?? false

  return (
    <div className="p-8 max-w-6xl">
      {/* Header */}
      <div className="flex items-start justify-between mb-8">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 bg-gradient-to-br from-purple-500 to-indigo-600 rounded-xl flex items-center justify-center shadow-hover shadow-purple-900/20">
            <Bot size={22} className="text-white" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-bold text-slate-900">Agent AI</h1>
              <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-semibold ${live ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-100 text-slate-500'}`}>
                <span className={`w-1.5 h-1.5 rounded-full ${live ? 'bg-emerald-500 animate-pulse' : 'bg-slate-400'}`} />
                {live ? 'Live' : 'Stopped'}
              </span>
            </div>
            <p className="text-slate-500 mt-0.5 text-sm">The closed-loop worker that triages cases, denies abusive requests, and heals broken certificates on its own.</p>
          </div>
        </div>
        <div className="flex gap-2 shrink-0">
          <button onClick={() => runMut.mutate()} disabled={runMut.isPending} className="btn-outline text-sm">
            {runMut.isPending ? <RefreshCw size={14} className="animate-spin" /> : <Zap size={14} />}
            Run now
          </button>
          {isAdmin && (
            <button onClick={() => toggleLoopMut.mutate()} disabled={toggleLoopMut.isPending} className={live ? 'btn-outline text-sm border-red-200 text-red-600 hover:bg-red-50' : 'btn-primary text-sm'}>
              {live ? <Square size={14} /> : <Play size={14} />}
              {live ? 'Stop loop' : 'Start loop'}
            </button>
          )}
        </div>
      </div>

      {/* Stats row */}
      <div className="grid grid-cols-4 gap-4 mb-6">
        <div className="card p-5">
          <div className="text-xs text-slate-500 mb-1">Total runs</div>
          <div className="stat-value text-2xl">{status?.total_runs ?? 0}</div>
        </div>
        <div className="card p-5">
          <div className="text-xs text-slate-500 mb-1">Tasks auto-resolved</div>
          <div className="stat-value text-2xl text-emerald-600">{status?.total_tasks_resolved ?? 0}</div>
        </div>
        <div className="card p-5">
          <div className="text-xs text-slate-500 mb-1">Last run status</div>
          <div className="mt-1">
            {status?.latest_run ? (
              <span className={`inline-flex px-2.5 py-1 rounded-full text-xs font-medium ${RUN_STYLES[status.latest_run.status] ?? 'bg-slate-100 text-slate-500'}`}>
                {status.latest_run.status}
              </span>
            ) : <span className="text-sm text-slate-400">Never run</span>}
          </div>
        </div>
        <div className="card p-5">
          <div className="text-xs text-slate-500 mb-1">Last run was</div>
          <div className="text-sm font-medium text-slate-700 mt-1.5">{status?.latest_run ? timeAgo(status.latest_run.started_at) : '—'}</div>
        </div>
      </div>

      {/* Admin config */}
      {isAdmin && config && (
        <div className="card mb-6">
          <button onClick={() => setShowConfig((v) => !v)} className="w-full flex items-center justify-between px-5 py-4">
            <div className="flex items-center gap-2 font-semibold text-slate-900 text-sm"><Settings size={15} /> Agent configuration</div>
            {showConfig ? <ChevronDown size={16} className="text-slate-400" /> : <ChevronRight size={16} className="text-slate-400" />}
          </button>
          {showConfig && (
            <div className="px-5 pb-5 border-t border-slate-100 pt-4 grid grid-cols-2 gap-4">
              <label className="flex items-center justify-between card p-3 cursor-pointer">
                <span className="text-sm text-slate-700">Agent enabled</span>
                <input type="checkbox" checked={config.enabled} onChange={(e) => configMut.mutate({ enabled: e.target.checked })} className="accent-brand-600 w-4 h-4" />
              </label>
              <label className="flex items-center justify-between card p-3 cursor-pointer">
                <span className="text-sm text-slate-700">Auto-deny repeat offenders</span>
                <input type="checkbox" checked={config.auto_deny_repeat_offenders} onChange={(e) => configMut.mutate({ auto_deny_repeat_offenders: e.target.checked })} className="accent-brand-600 w-4 h-4" />
              </label>
              <div className="card p-3">
                <div className="text-sm text-slate-700 mb-1">Scan interval (minutes)</div>
                <input type="number" min={1} max={1440} defaultValue={config.scan_interval_minutes}
                  onBlur={(e) => { const v = Number(e.target.value); if (v && v !== config.scan_interval_minutes) configMut.mutate({ scan_interval_minutes: v }) }}
                  className="input" />
              </div>
              <div className="card p-3">
                <div className="text-sm text-slate-700 mb-1">Brain model</div>
                <div className="text-xs font-mono text-slate-500 px-1 py-1.5">{config.model}</div>
              </div>
            </div>
          )}
        </div>
      )}

      <div className="grid grid-cols-2 gap-5 mb-6">
        <AgentLiveFeed />
        <AgentArchitectureDiagram />
      </div>

      <div className="grid grid-cols-5 gap-5">
        {/* Run history */}
        <div className="col-span-2 card">
          <div className="flex items-center gap-2 px-5 py-4 border-b border-slate-100 font-semibold text-slate-900 text-sm">
            <Activity size={15} /> Run history
          </div>
          {runs.length === 0 ? (
            <div className="text-center py-10 text-slate-400 text-sm">No runs yet — click "Run now" to try it.</div>
          ) : (
            <div className="divide-y divide-slate-50 max-h-[480px] overflow-y-auto">
              {runs.map((r) => (
                <div key={r.id} className="px-5 py-3 flex items-center gap-3">
                  <span className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium shrink-0 ${RUN_STYLES[r.status] ?? 'bg-slate-100 text-slate-500'}`}>{r.status}</span>
                  <div className="flex-1 min-w-0">
                    <div className="text-xs text-slate-600">{r.trigger} · {timeAgo(r.started_at)}</div>
                    <div className="text-xs text-slate-400">found {r.tasks_found} · resolved {r.tasks_resolved} · skipped {r.tasks_skipped}{r.tasks_failed ? ` · failed ${r.tasks_failed}` : ''}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Task history with reasoning */}
        <div className="col-span-3 card">
          <div className="flex items-center gap-2 px-5 py-4 border-b border-slate-100 font-semibold text-slate-900 text-sm">
            <Bot size={15} /> What the agent decided, and why
          </div>
          {tasks.length === 0 ? (
            <div className="text-center py-10 text-slate-400 text-sm">No tasks processed yet.</div>
          ) : (
            <div className="max-h-[480px] overflow-y-auto">
              {tasks.map((t) => <TaskRow key={t.id} task={t} />)}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
