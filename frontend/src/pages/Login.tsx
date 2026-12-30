import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Shield, Eye, EyeOff, Fingerprint, GitBranch, Bell, ArrowRight } from 'lucide-react'
import toast from 'react-hot-toast'
import { login } from '../api/auth'
import { getErrorMessage } from '../api/errors'
import { useAuth } from '../contexts/AuthContext'

const HIGHLIGHTS = [
  { icon: Fingerprint, text: 'ContentDNA fingerprinting catches re-uploads even after AI edits' },
  { icon: GitBranch, text: 'MerkleChain certificates give you court-admissible proof of ownership' },
  { icon: Bell, text: 'One-tap Allow / Block — no lawyers, no manual takedown delays' },
]

export default function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const { setToken } = useAuth()
  const navigate = useNavigate()

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      const { access_token } = await login(email, password)
      setToken(access_token)
      navigate('/dashboard')
    } catch (err: any) {
      toast.error(getErrorMessage(err, 'Login failed'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-screen flex bg-white">
      {/* Brand panel */}
      <div className="hidden lg:flex lg:w-[46%] relative flex-col justify-between p-12 overflow-hidden bg-gradient-to-br from-slate-950 via-slate-900 to-indigo-950">
        <div className="absolute inset-0 opacity-20" style={{ backgroundImage: 'radial-gradient(circle at 20% 20%, rgba(99,102,241,0.5), transparent 40%), radial-gradient(circle at 80% 70%, rgba(16,185,129,0.35), transparent 45%)' }} />
        <div className="relative">
          <Link to="/" className="inline-flex items-center gap-2.5">
            <div className="w-9 h-9 bg-brand-500 rounded-xl flex items-center justify-center shadow-lg shadow-brand-900/40">
              <Shield size={18} className="text-white" />
            </div>
            <span className="text-white font-semibold tracking-tight">LikenessGuard</span>
          </Link>
        </div>

        <div className="relative">
          <h2 className="text-3xl font-bold text-white leading-tight tracking-tight">
            Your face.<br />Your content.<br /><span className="text-brand-400">Your decision.</span>
          </h2>
          <p className="text-slate-400 mt-4 text-sm max-w-sm leading-relaxed">
            Five cryptographic protection layers stand between your content and unauthorized AI use — watermarking, fingerprinting, and tamper-evident certificates, working 24/7.
          </p>
          <div className="mt-8 space-y-4">
            {HIGHLIGHTS.map(({ icon: Icon, text }) => (
              <div key={text} className="flex items-start gap-3">
                <div className="w-7 h-7 rounded-lg bg-white/10 flex items-center justify-center shrink-0 mt-0.5">
                  <Icon size={13} className="text-brand-300" />
                </div>
                <p className="text-sm text-slate-300 leading-snug">{text}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="relative flex items-center gap-6 text-xs text-slate-500">
          <span>10M+ items protected</span>
          <span className="w-1 h-1 rounded-full bg-slate-700" />
          <span>99.7% detection accuracy</span>
        </div>
      </div>

      {/* Form panel */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-sm">
          <div className="lg:hidden flex items-center gap-2.5 mb-8">
            <div className="w-9 h-9 bg-brand-500 rounded-xl flex items-center justify-center">
              <Shield size={18} className="text-white" />
            </div>
            <span className="text-slate-900 font-semibold tracking-tight">LikenessGuard</span>
          </div>

          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Welcome back</h1>
          <p className="text-slate-500 mt-1.5 text-sm">Sign in to manage your protected content.</p>

          <form onSubmit={submit} className="mt-7 space-y-4">
            <div>
              <label className="label">Email</label>
              <input className="input" type="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
            </div>
            <div>
              <div className="flex items-center justify-between">
                <label className="label mb-0">Password</label>
              </div>
              <div className="relative mt-1.5">
                <input className="input pr-10" type={show ? 'text' : 'password'} required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" />
                <button type="button" onClick={() => setShow(!show)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 transition-colors">
                  {show ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>
            <button type="submit" disabled={busy} className="btn-primary w-full justify-center py-2.5 group">
              {busy ? (
                <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
              ) : (
                <>Sign In <ArrowRight size={15} className="transition-transform group-hover:translate-x-0.5" /></>
              )}
            </button>
          </form>

          <p className="text-center text-slate-500 text-sm mt-6">
            Don't have an account?{' '}
            <Link to="/register" className="text-brand-600 hover:text-brand-700 font-medium">Create one</Link>
          </p>
        </div>
      </div>
    </div>
  )
}
