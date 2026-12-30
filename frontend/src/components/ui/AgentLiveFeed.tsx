import { useEffect, useRef, useState } from 'react'
import { Radio, WifiOff } from 'lucide-react'

interface AgentEvent {
  type: string
  at: string
  [key: string]: unknown
}

const EVENT_LABEL: Record<string, string> = {
  cycle_started: 'Cycle started',
  task_found: 'Task found',
  decision_made: 'Decision made',
  action_executed: 'Action executed',
  cycle_completed: 'Cycle completed',
}

const EVENT_COLOR: Record<string, string> = {
  cycle_started: 'bg-indigo-100 text-indigo-700',
  task_found: 'bg-amber-100 text-amber-700',
  decision_made: 'bg-purple-100 text-purple-700',
  action_executed: 'bg-emerald-100 text-emerald-700',
  cycle_completed: 'bg-slate-200 text-slate-700',
}

function wsUrl(path: string): string {
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  const token = localStorage.getItem('lg_token') ?? ''
  return `${proto}://${window.location.host}${path}?token=${encodeURIComponent(token)}`
}

function describe(ev: AgentEvent): string {
  switch (ev.type) {
    case 'cycle_started':
      return `trigger=${ev.trigger} · ${ev.tasks_found} task(s) found`
    case 'task_found':
      return `${ev.task_type} · ${String(ev.entity_id).slice(0, 8)}`
    case 'decision_made':
      return `${ev.tool} via ${ev.brain}${ev.confidence != null ? ` · ${Math.round(Number(ev.confidence) * 100)}%` : ''}`
    case 'action_executed':
      return `${ev.status}${ev.action ? ` · ${ev.action}` : ''}`
    case 'cycle_completed':
      return `resolved ${ev.tasks_resolved} · skipped ${ev.tasks_skipped} · failed ${ev.tasks_failed}`
    default:
      return ''
  }
}

/** Live feed of the agent's own decisions, streamed over the /api/v1/agent/ws WebSocket. */
export default function AgentLiveFeed() {
  const [events, setEvents] = useState<AgentEvent[]>([])
  const [connected, setConnected] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)
  const retryRef = useRef(0)

  useEffect(() => {
    let cancelled = false
    let retryTimer: ReturnType<typeof setTimeout>

    function connect() {
      if (cancelled) return
      const ws = new WebSocket(wsUrl('/api/v1/agent/ws'))
      wsRef.current = ws

      ws.onopen = () => { retryRef.current = 0; setConnected(true) }
      ws.onclose = () => {
        setConnected(false)
        if (cancelled) return
        const delay = Math.min(15_000, 1000 * 2 ** retryRef.current)
        retryRef.current += 1
        retryTimer = setTimeout(connect, delay)
      }
      ws.onerror = () => ws.close()
      ws.onmessage = (msg) => {
        try {
          const ev = JSON.parse(msg.data) as AgentEvent
          if (ev.type === 'heartbeat') return
          setEvents((prev) => [ev, ...prev].slice(0, 50))
        } catch {
          // ignore malformed frames
        }
      }
    }
    connect()

    return () => {
      cancelled = true
      clearTimeout(retryTimer)
      wsRef.current?.close()
    }
  }, [])

  return (
    <div className="card">
      <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100">
        <div className="flex items-center gap-2 font-semibold text-slate-900 text-sm">
          <Radio size={15} /> Live agent flow
        </div>
        <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-semibold ${connected ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-100 text-slate-500'}`}>
          {connected ? <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" /> : <WifiOff size={11} />}
          {connected ? 'Streaming' : 'Reconnecting…'}
        </span>
      </div>
      {events.length === 0 ? (
        <div className="text-center py-10 text-slate-400 text-sm">
          Waiting for the next cycle — events appear here the moment the agent acts.
        </div>
      ) : (
        <div className="max-h-[340px] overflow-y-auto divide-y divide-slate-50">
          {events.map((ev, i) => (
            <div key={i} className="px-5 py-2.5 flex items-center gap-3">
              <span className={`shrink-0 px-2 py-0.5 rounded-full text-xs font-medium ${EVENT_COLOR[ev.type] ?? 'bg-slate-100 text-slate-500'}`}>
                {EVENT_LABEL[ev.type] ?? ev.type}
              </span>
              <span className="text-xs text-slate-600 truncate flex-1">{describe(ev)}</span>
              <span className="text-xs text-slate-400 shrink-0 tabular-nums">
                {new Date(ev.at).toLocaleTimeString()}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
