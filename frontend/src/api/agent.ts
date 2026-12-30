import api from './client'

export interface AgentRun {
  id: string
  trigger: string
  status: string
  tasks_found: number
  tasks_resolved: number
  tasks_skipped: number
  tasks_failed: number
  error: string | null
  started_at: string
  finished_at: string | null
}

export interface AgentTask {
  id: string
  run_id: string
  task_type: string
  entity_type: string
  entity_id: string
  status: string
  reasoning: string | null
  action_taken: string | null
  confidence: number | null
  created_at: string
  resolved_at: string | null
}

export interface AgentConfig {
  id: string
  enabled: boolean
  auto_review_threshold: number
  auto_dismiss_threshold: number
  auto_deny_repeat_offenders: boolean
  auto_dmca_draft: boolean
  scan_interval_minutes: number
  model: string
  updated_at: string
}

export interface AgentStatus {
  loop_running: boolean
  latest_run: AgentRun | null
  total_runs: number
  total_tasks_resolved: number
}

export const getAgentStatus = () => api.get<AgentStatus>('/agent/status').then((r) => r.data)
export const triggerAgentRun = () => api.post<AgentRun>('/agent/run').then((r) => r.data)
export const listAgentRuns = (limit = 20) => api.get<AgentRun[]>('/agent/runs', { params: { limit } }).then((r) => r.data)
export const listAgentTasks = (limit = 50) => api.get<AgentTask[]>('/agent/tasks', { params: { limit } }).then((r) => r.data)
export const getAgentConfig = () => api.get<AgentConfig>('/agent/config').then((r) => r.data)
export const updateAgentConfig = (patch: Partial<AgentConfig>) => api.put<AgentConfig>('/agent/config', patch).then((r) => r.data)
export const startAgentLoop = () => api.post('/agent/start').then((r) => r.data)
export const stopAgentLoop = () => api.post('/agent/stop').then((r) => r.data)

export interface ChatMessage { role: 'user' | 'assistant'; content: string }
export const chatWithAgent = (message: string, history: ChatMessage[]) =>
  api.post<{ reply: string; source: string }>('/agent/chat', { message, history }).then((r) => r.data)
