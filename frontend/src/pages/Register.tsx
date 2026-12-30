import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Shield, ShieldCheck, Zap, FileCheck, ArrowRight } from 'lucide-react'
import toast from 'react-hot-toast'
import { register } from '../api/auth'
import { getErrorMessage } from '../api/errors'
import { useAuth } from '../contexts/AuthContext'

const HIGHLIGHTS = [
  { icon: ShieldCheck, text: 'Invisible watermark survives re-encoding, cropping and AI edits' },
  { icon: Zap, text: 'Protection applied in under 10 seconds, no technical setup' },
  { icon: FileCheck, text: 'Signed ownership certificate, verifiable by anyone, anytime' },
]

export default function Register() {
  const [form, setForm] = useState({ full_name: '', email: '', password: '' })
  const [busy, setBusy] = useState(false)
  const { setToken } = useAuth()
  const navigate = useNavigate()

  const update = (k: string) => (e: any) => setForm({ ...form, [k]: e.target.value })
  const pwScore = form.password.length === 0 ? 0 : form.password.length < 8 ? 1 : form.password.length < 12 ? 2 : 3
  const pwLabel = ['', 'Weak', 'Good', 'Strong'][pwScore]
  const pwColor = ['', 'bg-red-400', 'bg-amber-400', 'bg-emerald-500'][pwScore]

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      const { access_token } = await register(form.email, form.full_name, form.password)
      setToken(access_token)
      navigate('/dashboard')
      toast.success('Account created!')
    } catch (err: any) {
      toast.error(getErrorMessage(err, 'Registration failed'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-screen flex bg-white">
      {/* Brand panel */}
      <div className="hidden lg:flex lg:w-[46%] relative flex-col justify-between p-12 overflow-hidden bg-gradient-to-br from-slate-950 via-slate-900 to-indigo-950">
        <div className="absolute inset-0 opacity-20" style={{ backgroundImage: 'radial-gradient(circle at 25% 15%, rgba(99,102,241,0.5), transparent 40%), radial-gradient(circle at 75% 75%, rgba(245,158,11,0.3), transparent 45%)' }} />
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
            Protect it<br />before you<br /><span className="text-brand-400">post it.</span>
          </h2>
          <p className="text-slate-400 mt-4 text-sm max-w-sm leading-relaxed">
            Register free and get an invisible watermark, a cryptographic fingerprint, and a signed ownership certificate on every upload.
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
          <span>Free to start</span>
          <span className="w-1 h-1 rounded-full bg-slate-700" />
          <span>No credit card required</span>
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

          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Create your account</h1>
          <p className="text-slate-500 mt-1.5 text-sm">Start protecting your content today.</p>

          <form onSubmit={submit} className="mt-7 space-y-4">
            <div>
              <label className="label">Full name</label>
              <input className="input" required autoFocus value={form.full_name} onChange={update('full_name')} placeholder="Maya Sharma" />
            </div>
            <div>
              <label className="label">Email</label>
              <input className="input" type="email" required value={form.email} onChange={update('email')} placeholder="you@example.com" />
            </div>
            <div>
              <label className="label">Password</label>
              <input className="input" type="password" required minLength={8} value={form.password} onChange={update('password')} placeholder="At least 8 characters" />
              {form.password.length > 0 && (
                <div className="flex items-center gap-2 mt-1.5">
                  <div className="flex-1 h-1 rounded-full bg-slate-100 overflow-hidden">
                    <div className={`h-full rounded-full transition-all ${pwColor}`} style={{ width: `${(pwScore / 3) * 100}%` }} />
                  </div>
                  <span className="text-xs text-slate-400 w-10 text-right">{pwLabel}</span>
                </div>
              )}
            </div>
            <button type="submit" disabled={busy} className="btn-primary w-full justify-center py-2.5 group">
              {busy ? (
                <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
              ) : (
                <>Create Account <ArrowRight size={15} className="transition-transform group-hover:translate-x-0.5" /></>
              )}
            </button>
          </form>

          <p className="text-center text-slate-500 text-sm mt-6">
            Already have an account?{' '}
            <Link to="/login" className="text-brand-600 hover:text-brand-700 font-medium">Sign in</Link>
          </p>
        </div>
      </div>
    </div>
  )
}
