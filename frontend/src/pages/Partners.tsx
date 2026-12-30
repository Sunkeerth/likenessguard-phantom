import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Key, Trash2, Copy, CheckCircle, Code, Globe, Zap, Shield } from 'lucide-react'
import toast from 'react-hot-toast'
import { listApiClients, createApiClient, deactivateApiClient, type ApiClientCreated } from '../api/admin'
import { getErrorMessage } from '../api/errors'

function CopyBox({ value }: { value: string; label: string }) {
  const [copied, setCopied] = useState(false)
  const copy = () => {
    navigator.clipboard.writeText(value)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }
  return (
    <div className="bg-slate-900 rounded-lg p-3 flex items-start gap-2 font-mono text-xs">
      <pre className="flex-1 text-emerald-400 whitespace-pre-wrap break-all">{value}</pre>
      <button onClick={copy} className="text-slate-400 hover:text-white transition-colors shrink-0 mt-0.5">
        {copied ? <CheckCircle size={14} className="text-emerald-400" /> : <Copy size={14} />}
      </button>
    </div>
  )
}

const CURL_EXAMPLE = `curl -X POST https://api.likenessguard.com/api/v1/gate/check \\
  -H "X-API-Key: YOUR_API_KEY" \\
  -F "file=@upload.mp4" \\
  -F "uploader_handle=@user123" \\
  -F "platform=instagram" \\
  -F "intended_use=repost" \\
  -F "callback_url=https://yourplatform.com/hooks/likeness"`

const PYTHON_EXAMPLE = `import requests

def check_before_publish(file_path, uploader_handle, api_key):
    with open(file_path, "rb") as f:
        resp = requests.post(
            "https://api.likenessguard.com/api/v1/gate/check",
            headers={"X-API-Key": api_key},
            files={"file": f},
            data={
                "uploader_handle": uploader_handle,
                "platform": "instagram",
                "intended_use": "repost",
            }
        )
    result = resp.json()
    # decision: "not_protected" | "approved" | "hold" | "denied"
    return result["decision"]`

const RESPONSE_EXAMPLE = `{
  "decision": "hold",
  "usage_request_id": "req_abc123",
  "detected_by": "fingerprint",
  "is_modified": true,
  "modified_ratio": 0.06,
  "message": "Owner notified — wait for their decision (up to 72h)"
}`

export default function Partners() {
  const [showCreate, setShowCreate] = useState(false)
  const [name, setName] = useState('')
  const [created, setCreated] = useState<ApiClientCreated | null>(null)
  const [activeTab, setActiveTab] = useState<'keys' | 'docs'>('keys')
  const qc = useQueryClient()

  const { data: clients = [], isLoading } = useQuery({
    queryKey: ['api-clients'],
    queryFn: listApiClients,
  })

  const createMut = useMutation({
    mutationFn: () => createApiClient(name.trim()),
    onSuccess: (data) => {
      setCreated(data)
      setName('')
      setShowCreate(false)
      qc.invalidateQueries({ queryKey: ['api-clients'] })
      toast.success('API key created — save it now, it won\'t be shown again')
    },
    onError: (err: any) => {
      toast.error(getErrorMessage(err, 'Failed to create key — are you logged in as an admin?'))
    },
  })

  const deleteMut = useMutation({
    mutationFn: (id: string) => deactivateApiClient(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['api-clients'] })
      toast.success('API client deactivated')
    },
  })

  return (
    <div className="p-8 max-w-5xl">
      {/* Header */}
      <div className="mb-8">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-10 h-10 bg-brand-600 rounded-xl flex items-center justify-center">
            <Globe size={20} className="text-white" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Platform Partners</h1>
            <p className="text-slate-500 text-sm">Issue API keys to social media platforms integrating the LikenessGuard Publish Gate.</p>
          </div>
        </div>
      </div>

      {/* How it works */}
      <div className="grid grid-cols-3 gap-4 mb-8">
        {[
          { icon: Globe, title: 'Platform uploads', desc: 'User uploads content to Instagram / YouTube', color: 'bg-blue-50 text-blue-600' },
          { icon: Zap, title: 'Gate check', desc: 'Platform calls our API before publishing — takes ~200ms', color: 'bg-amber-50 text-amber-600' },
          { icon: Shield, title: 'Owner decides', desc: 'If matched, owner gets email to Allow or Block in 72h', color: 'bg-emerald-50 text-emerald-600' },
        ].map(({ icon: Icon, title, desc, color }) => (
          <div key={title} className="card p-4 flex gap-3">
            <div className={`w-9 h-9 rounded-lg flex items-center justify-center shrink-0 ${color}`}>
              <Icon size={18} />
            </div>
            <div>
              <div className="text-sm font-semibold text-slate-900">{title}</div>
              <div className="text-xs text-slate-500 mt-0.5">{desc}</div>
            </div>
          </div>
        ))}
      </div>

      {/* Tabs */}
      <div className="flex gap-1 mb-6 bg-slate-100 p-1 rounded-lg w-fit">
        <button
          onClick={() => setActiveTab('keys')}
          className={`px-4 py-1.5 rounded-md text-sm font-medium transition-colors ${activeTab === 'keys' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}
        >
          <Key size={13} className="inline mr-1.5" />API Keys
        </button>
        <button
          onClick={() => setActiveTab('docs')}
          className={`px-4 py-1.5 rounded-md text-sm font-medium transition-colors ${activeTab === 'docs' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}
        >
          <Code size={13} className="inline mr-1.5" />Integration Docs
        </button>
      </div>

      {activeTab === 'keys' && (
        <>
          {/* New key created banner */}
          {created && (
            <div className="mb-6 card p-5 border-2 border-emerald-300 bg-emerald-50">
              <div className="flex items-center gap-2 mb-3">
                <CheckCircle size={18} className="text-emerald-600" />
                <span className="font-semibold text-emerald-900">API key for "{created.name}" — save this now</span>
              </div>
              <p className="text-xs text-emerald-700 mb-3">This key will NOT be shown again. Copy it and store it securely.</p>
              <CopyBox value={created.api_key} label="API Key" />
              <button onClick={() => setCreated(null)} className="mt-3 text-xs text-emerald-700 hover:text-emerald-900 underline">
                I've saved it — dismiss
              </button>
            </div>
          )}

          {/* Create form */}
          {showCreate ? (
            <div className="card p-5 mb-6">
              <h3 className="font-semibold text-slate-900 mb-3">New Platform Partner</h3>
              <div className="flex gap-3">
                <input
                  className="input flex-1"
                  placeholder="e.g. Instagram Test, YouTube Sandbox…"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && name.trim().length >= 2 && createMut.mutate()}
                  autoFocus
                />
                <button
                  onClick={() => createMut.mutate()}
                  disabled={name.trim().length < 2 || createMut.isPending}
                  className="btn-primary"
                >
                  {createMut.isPending ? <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" /> : 'Create Key'}
                </button>
                <button onClick={() => { setShowCreate(false); setName('') }} className="btn-outline">Cancel</button>
              </div>
              <p className="text-xs text-slate-400 mt-2">Use a descriptive name — e.g. the platform name and environment (prod/sandbox).</p>
            </div>
          ) : (
            <div className="flex justify-between items-center mb-4">
              <span className="text-sm text-slate-500">{clients.length} partner{clients.length !== 1 ? 's' : ''} registered</span>
              <button onClick={() => setShowCreate(true)} className="btn-primary">
                <Plus size={15} /> Add Platform Partner
              </button>
            </div>
          )}

          {/* Key list */}
          {isLoading ? (
            <div className="flex justify-center py-10"><div className="w-5 h-5 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" /></div>
          ) : clients.length === 0 ? (
            <div className="card flex flex-col items-center justify-center py-16 text-center">
              <Key size={36} className="text-slate-300 mb-3" />
              <h3 className="text-slate-700 font-semibold">No platform partners yet</h3>
              <p className="text-slate-400 text-sm mt-1 mb-4">Create an API key for each social media platform you're onboarding.</p>
              <button onClick={() => setShowCreate(true)} className="btn-primary"><Plus size={15} /> Add first partner</button>
            </div>
          ) : (
            <div className="card divide-y divide-slate-50">
              {clients.map((c) => (
                <div key={c.id} className="flex items-center gap-4 px-5 py-4">
                  <div className={`w-2.5 h-2.5 rounded-full shrink-0 ${c.is_active ? 'bg-emerald-400' : 'bg-slate-300'}`} />
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-medium text-slate-900">{c.name}</div>
                    <div className="text-xs text-slate-400">ID: {c.id.slice(0, 8)} · Added {new Date(c.created_at).toLocaleDateString()}</div>
                  </div>
                  <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${c.is_active ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-100 text-slate-500'}`}>
                    {c.is_active ? 'Active' : 'Deactivated'}
                  </span>
                  {c.is_active && (
                    <button
                      onClick={() => deleteMut.mutate(c.id)}
                      className="text-slate-400 hover:text-red-500 transition-colors p-1"
                      title="Deactivate"
                    >
                      <Trash2 size={15} />
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {activeTab === 'docs' && (
        <div className="space-y-6">
          <div className="card p-6">
            <h3 className="font-semibold text-slate-900 mb-1 flex items-center gap-2"><Code size={16} className="text-brand-500" /> Endpoint</h3>
            <p className="text-xs text-slate-500 mb-3">Call this once per upload, before it goes live. Pass the file and the uploader's handle.</p>
            <div className="bg-slate-100 rounded-lg px-3 py-2 font-mono text-xs text-slate-700 mb-1">
              <span className="text-brand-600 font-semibold">POST</span> /api/v1/gate/check
            </div>
            <div className="text-xs text-slate-500">Authentication: <code className="bg-slate-100 px-1 rounded">X-API-Key: &lt;your key&gt;</code></div>
          </div>

          <div className="card p-6">
            <h3 className="font-semibold text-slate-900 mb-3">cURL example</h3>
            <CopyBox value={CURL_EXAMPLE} label="cURL" />
          </div>

          <div className="card p-6">
            <h3 className="font-semibold text-slate-900 mb-3">Python example</h3>
            <CopyBox value={PYTHON_EXAMPLE} label="Python" />
          </div>

          <div className="card p-6">
            <h3 className="font-semibold text-slate-900 mb-1">Response</h3>
            <p className="text-xs text-slate-500 mb-3">
              <code className="bg-slate-100 px-1 rounded">decision</code> is one of:{' '}
              <span className="text-emerald-600 font-mono">not_protected</span> (safe to publish) ·{' '}
              <span className="text-amber-600 font-mono">hold</span> (owner notified — wait) ·{' '}
              <span className="text-emerald-600 font-mono">approved</span> (owner approved) ·{' '}
              <span className="text-red-600 font-mono">denied</span> (owner blocked — do not publish)
            </p>
            <CopyBox value={RESPONSE_EXAMPLE} label="Response JSON" />
          </div>

          <div className="card p-6">
            <h3 className="font-semibold text-slate-900 mb-3">Poll for decision</h3>
            <p className="text-xs text-slate-500 mb-3">When <code className="bg-slate-100 px-1 rounded">decision = "hold"</code>, poll until it resolves (or use the callback_url webhook).</p>
            <CopyBox
              label="Poll"
              value={`GET /api/v1/gate/status/{usage_request_id}\nX-API-Key: YOUR_API_KEY`}
            />
          </div>
        </div>
      )}
    </div>
  )
}
