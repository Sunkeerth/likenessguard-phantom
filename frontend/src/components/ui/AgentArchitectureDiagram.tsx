/**
 * Static diagram of the closed-loop agent's actual architecture: scan →
 * LangGraph-orchestrated brain → tool execution → audit log, with the two
 * things that make it a *closed* loop (threshold retuning) and a *live* one
 * (the Redis-backed event feed this page's Live Flow panel reads from).
 */
const NODE = {
  w: 148,
  h: 56,
}

function Node({
  x, y, label, sub, fill, stroke,
}: { x: number; y: number; label: string; sub?: string; fill: string; stroke: string }) {
  return (
    <g transform={`translate(${x},${y})`}>
      <rect width={NODE.w} height={NODE.h} rx={10} fill={fill} stroke={stroke} strokeWidth={1.5} />
      <text x={NODE.w / 2} y={sub ? 23 : 32} textAnchor="middle" fontSize={12.5} fontWeight={600} fill="#1e293b">
        {label}
      </text>
      {sub && (
        <text x={NODE.w / 2} y={40} textAnchor="middle" fontSize={10} fill="#64748b">
          {sub}
        </text>
      )}
    </g>
  )
}

function Arrow({ d, dashed }: { d: string; dashed?: boolean }) {
  return (
    <path
      d={d}
      fill="none"
      stroke="#94a3b8"
      strokeWidth={1.75}
      strokeDasharray={dashed ? '4 3' : undefined}
      markerEnd="url(#arrowhead)"
    />
  )
}

export default function AgentArchitectureDiagram() {
  return (
    <div className="card">
      <div className="px-5 py-4 border-b border-slate-100 font-semibold text-slate-900 text-sm">
        How a decision actually happens
      </div>
      <div className="p-4 overflow-x-auto">
        <svg viewBox="0 0 980 300" width="100%" height="300" style={{ minWidth: 860 }}>
          <defs>
            <marker id="arrowhead" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
              <path d="M0,0 L8,4 L0,8 Z" fill="#94a3b8" />
            </marker>
          </defs>

          {/* Row 1: the main pipeline */}
          <Node x={10} y={30} label="Scan DB" sub="every N minutes" fill="#eef2ff" stroke="#c7d2fe" />
          <Node x={210} y={30} label="Task found" sub="case / usage / cert" fill="#fffbeb" stroke="#fde68a" />
          <Node x={410} y={30} label="Brain (LangGraph)" sub="Claude ↔ Groq, one graph" fill="#faf5ff" stroke="#e9d5ff" />
          <Node x={610} y={30} label="Tool executor" sub="approve / dismiss / skip" fill="#ecfdf5" stroke="#a7f3d0" />
          <Node x={810} y={30} label="Audit log" sub="agent_tasks table" fill="#f1f5f9" stroke="#cbd5e1" />

          <Arrow d={`M${10 + NODE.w},58 H210`} />
          <Arrow d={`M${210 + NODE.w},58 H410`} />
          <Arrow d={`M${410 + NODE.w},58 H610`} />
          <Arrow d={`M${610 + NODE.w},58 H810`} />

          {/* Row 2: brain fallback chain, dropping down from the Brain node */}
          <Node x={360} y={150} label="Hand-rolled Claude" sub="fallback #2" fill="#f8fafc" stroke="#e2e8f0" />
          <Node x={360} y={222} label="Rules engine" sub="fallback #3 — always on" fill="#f8fafc" stroke="#e2e8f0" />
          <Arrow d="M484,86 V150" dashed />
          <Arrow d="M434,206 V222" dashed />
          <text x={620} y={168} fontSize={10.5} fill="#94a3b8">↳ each step only runs if the one above throws</text>

          {/* Closed-loop feedback: retuning thresholds */}
          <Node x={610} y={150} label="Retune thresholds" sub="staff overrides → AgentConfig" fill="#fff1f2" stroke="#fecdd3" />
          <path d="M810,58 V110 C810,140 680,140 680,150" fill="none" stroke="#fb7185" strokeWidth={1.75} markerEnd="url(#arrowhead)" />
          <path d="M610,178 C520,178 490,110 484,86" fill="none" stroke="#fb7185" strokeWidth={1.75} markerEnd="url(#arrowhead)" />
          <text x={830} y={135} fontSize={10.5} fill="#fb7185" textAnchor="end">this is what makes it closed-loop, not just cyclic</text>

          {/* Live feed branch */}
          <Node x={810} y={150} label="Redis pub/sub" sub="agent:events channel" fill="#eff6ff" stroke="#bfdbfe" />
          <Arrow d="M884,86 V150" />
          <Node x={810} y={222} label="This page" sub="WebSocket live feed" fill="#eff6ff" stroke="#bfdbfe" />
          <Arrow d="M884,206 V222" />
        </svg>
      </div>
    </div>
  )
}
