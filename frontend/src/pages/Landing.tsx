import { Link } from 'react-router-dom'
import {
  Shield, Zap, Eye, Lock, Bell, FileCheck,
  ArrowRight, CheckCircle, Star,
  Video, Camera, Music2, Fingerprint, GitBranch, Hash, Key,
  ChevronRight, Layers, Database, Cpu,
} from 'lucide-react'

// ─── Static data ────────────────────────────────────────────────────────────

const NAV_LINKS = [
  { label: 'How it works', href: '#how-it-works' },
  { label: 'Technology',   href: '#technology' },
  { label: 'Pricing',      href: '#pricing' },
]

const STATS = [
  { value: '10M+',  label: 'Content items protected' },
  { value: '99.7%', label: 'Detection accuracy' },
  { value: '<2s',   label: 'Gate response time' },
  { value: '5',     label: 'Protection layers' },
]

const STEPS = [
  {
    num: '01', icon: Shield,
    title: 'Upload & protect',
    desc: 'Upload your video or photo. We embed an invisible DWT-DCT-SVD watermark, compute your ContentDNA™ fingerprint, and issue a MerkleChain™ ownership certificate — all in under 10 seconds.',
  },
  {
    num: '02', icon: Eye,
    title: 'Detect re-uploads',
    desc: 'Audio + visual fingerprinting watches every platform 24/7. The moment someone reposts your content — exact copy or AI-modified — you get an alert with match confidence and modification score.',
  },
  {
    num: '03', icon: Bell,
    title: 'Allow or Block instantly',
    desc: 'Get a one-tap email link. No login required. Your decision flows to the platform\'s publish gate in real time — no lawyers, no manual takedown delays.',
  },
]

const PROTECTION_LAYERS = [
  {
    num: 1,
    name: 'DWT-DCT-SVD Watermark',
    badge: 'Invisible',
    desc: 'Embeds a 31-bit mark directly in the wavelet coefficients of your content. Survives compression, re-encoding, cropping, and AI-modification. Used as the backbone of professional broadcast watermarking.',
    icon: Shield,
    color: 'from-indigo-500 to-indigo-700',
    glow: 'shadow-indigo-500/30',
    tech: 'DWT + DCT + SVD decomposition',
  },
  {
    num: 2,
    name: 'ContentDNA™ Fingerprint',
    badge: 'Quantum-Resilient',
    desc: 'A 512-bit multi-modal hash combining SHA3-256, BLAKE2b, and entropy-spread sampling across the full file. Breaking it requires forging three independent hash functions simultaneously — infeasible even with quantum computers.',
    icon: Fingerprint,
    color: 'from-cyan-500 to-cyan-700',
    glow: 'shadow-cyan-500/30',
    tech: 'SHA3-256 + BLAKE2b + XOR-fusion (512-bit)',
  },
  {
    num: 3,
    name: 'MerkleChain™ Manifest',
    badge: 'Tamper-Evident',
    desc: 'A Merkle tree over all protection layers (watermark ID, ContentDNA, file hash, usage terms, timestamp). Any modification to any field breaks the root — the same mechanism used in blockchain systems like Bitcoin and Ethereum.',
    icon: GitBranch,
    color: 'from-emerald-500 to-emerald-700',
    glow: 'shadow-emerald-500/30',
    tech: 'SHA3-256 binary Merkle tree',
  },
  {
    num: 4,
    name: 'Ed25519 Ownership Signature',
    badge: 'Court-Admissible',
    desc: 'The entire manifest is signed with an Ed25519 private key. The public key is published at /.well-known for independent verification. No trust in LikenessGuard required — anyone can verify the certificate offline.',
    icon: Key,
    color: 'from-amber-500 to-orange-600',
    glow: 'shadow-amber-500/30',
    tech: 'Ed25519 (Curve25519, RFC 8037)',
  },
  {
    num: 5,
    name: 'Immutable Audit Trail',
    badge: 'Blockchain-Inspired',
    desc: 'Every protection, scan, and decision is recorded in an append-only audit log. Each entry includes the previous entry\'s SHA3-256 hash, forming a hash-linked chain identical in structure to a blockchain ledger.',
    icon: Database,
    color: 'from-purple-500 to-purple-700',
    glow: 'shadow-purple-500/30',
    tech: 'SHA3-256 hash-linked append-only log',
  },
]

const FEATURES = [
  {
    icon: Shield,  title: 'Invisible watermarking',
    desc: 'DWT-DCT-SVD mark survives compression, re-encoding and AI editing.',
    color: 'bg-indigo-50 text-indigo-600',
  },
  {
    icon: Fingerprint, title: 'ContentDNA™',
    desc: '512-bit quantum-resilient multi-hash fingerprint — unique to every file.',
    color: 'bg-cyan-50 text-cyan-600',
  },
  {
    icon: GitBranch, title: 'MerkleChain™ certificates',
    desc: 'Tamper-evident Merkle tree ownership proof — blockchain-ready.',
    color: 'bg-emerald-50 text-emerald-600',
  },
  {
    icon: Zap, title: 'Real-time publish gate',
    desc: 'Platform Gate API holds uploads until you Allow or Block.',
    color: 'bg-amber-50 text-amber-600',
  },
  {
    icon: Eye, title: 'AI deepfake detection',
    desc: 'Flags AI-modified copies, not just exact re-uploads.',
    color: 'bg-rose-50 text-rose-600',
  },
  {
    icon: FileCheck, title: 'One-click DMCA takedowns',
    desc: 'Block a case → DMCA notice generated instantly, ready to submit.',
    color: 'bg-sky-50 text-sky-600',
  },
]

const PLATFORMS = [
  { label: 'YouTube',   Icon: Video,   color: 'text-red-500',   bg: 'bg-red-50' },
  { label: 'Instagram', Icon: Camera,  color: 'text-pink-500',  bg: 'bg-pink-50' },
  { label: 'TikTok',    Icon: Music2,  color: 'text-slate-800', bg: 'bg-slate-100' },
  { label: 'Twitter',   Icon: Zap,     color: 'text-sky-500',   bg: 'bg-sky-50' },
  { label: 'Facebook',  Icon: Layers,  color: 'text-blue-600',  bg: 'bg-blue-50' },
  { label: 'Twitch',    Icon: Cpu,     color: 'text-purple-600',bg: 'bg-purple-50' },
]

const PRICING = [
  {
    name: 'Starter',
    price: 'Free',
    sub: 'Forever',
    color: 'border-slate-200',
    btn: 'btn-outline',
    features: [
      '5 protected items',
      'ContentDNA™ fingerprint',
      'MerkleChain™ certificate',
      '1 platform monitored',
      'Email notifications',
    ],
    missing: ['Gate API access', 'DMCA generator', 'Priority support'],
  },
  {
    name: 'Creator',
    price: '$29',
    sub: 'per month',
    color: 'border-brand-500 ring-2 ring-brand-500',
    btn: 'btn-primary',
    badge: 'Most popular',
    features: [
      '500 protected items',
      'ContentDNA™ fingerprint',
      'MerkleChain™ certificate',
      'All 6 platforms monitored',
      'Email + webhook notifications',
      'Gate API access (100k checks/mo)',
      'DMCA notice generator',
    ],
    missing: ['Priority support'],
  },
  {
    name: 'Studio',
    price: '$99',
    sub: 'per month',
    color: 'border-slate-200',
    btn: 'btn-outline',
    features: [
      'Unlimited protected items',
      'ContentDNA™ fingerprint',
      'MerkleChain™ certificate',
      'All 6 platforms + custom crawlers',
      'Webhook + Slack + email alerts',
      'Gate API access (unlimited)',
      'DMCA notice generator',
      'SLA & priority support',
      'Team seats (5 users)',
    ],
    missing: [],
  },
]

const TESTIMONIALS = [
  {
    text: 'The ContentDNA fingerprint caught an AI-modified remix of my track on YouTube — even though the pitch was shifted and reverb added. Incredible.',
    name: 'Priya S.', role: 'Music producer',
  },
  {
    text: 'The MerkleChain certificate gave us everything for a DMCA notice. Our lawyer was impressed — it\'s the most rigorous provenance proof she\'d seen.',
    name: 'Marcus T.', role: 'Digital creator',
  },
  {
    text: 'Integrating the Gate API took two hours. Our creators now trust us because every upload is held until the rights holder decides. Zero complaints.',
    name: 'Sarah L.', role: 'Head of Product, media startup',
  },
]

// ─── Component ───────────────────────────────────────────────────────────────

export default function Landing() {
  return (
    <div className="min-h-screen bg-white font-sans antialiased">

      {/* ── Navbar ── */}
      <header className="fixed top-0 inset-x-0 z-50 bg-white/80 backdrop-blur-md border-b border-slate-100">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 bg-brand-600 rounded-lg flex items-center justify-center animate-glow-pulse">
              <Shield size={16} className="text-white" />
            </div>
            <span className="font-bold text-slate-900 text-lg tracking-tight">LikenessGuard</span>
          </div>

          <nav className="hidden md:flex items-center gap-8">
            {NAV_LINKS.map((l) => (
              <a key={l.label} href={l.href}
                className="text-sm text-slate-600 hover:text-slate-900 font-medium transition-colors">
                {l.label}
              </a>
            ))}
          </nav>

          <div className="flex items-center gap-3">
            <Link to="/login" className="hidden sm:inline-flex text-sm font-medium text-slate-700 hover:text-slate-900 transition-colors">
              Sign in
            </Link>
            <Link to="/register"
              className="inline-flex items-center gap-1.5 px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white text-sm font-semibold rounded-lg transition-colors shadow-sm">
              Get started <ArrowRight size={14} />
            </Link>
          </div>
        </div>
      </header>

      {/* ── Hero ── */}
      <section className="pt-28 pb-20 px-6 bg-gradient-to-b from-slate-950 via-slate-900 to-slate-950 relative overflow-hidden">
        {/* Background glows */}
        <div className="absolute inset-0 pointer-events-none">
          <div className="absolute top-1/2 left-1/4 -translate-y-1/2 w-[500px] h-[500px] bg-brand-600/15 rounded-full blur-[120px]" />
          <div className="absolute top-1/3 right-1/4 w-72 h-72 bg-cyan-500/10 rounded-full blur-[80px]" />
          <div className="absolute bottom-10 left-1/2 w-96 h-96 bg-purple-600/10 rounded-full blur-[100px]" />
          {/* Grid overlay */}
          <div className="absolute inset-0 opacity-[0.03]"
            style={{ backgroundImage: 'linear-gradient(#fff 1px,transparent 1px),linear-gradient(90deg,#fff 1px,transparent 1px)', backgroundSize: '48px 48px' }} />
        </div>

        <div className="max-w-7xl mx-auto relative">
          <div className="grid lg:grid-cols-2 gap-16 items-center">

            {/* Left — copy */}
            <div className="text-center lg:text-left">
              <div className="inline-flex items-center gap-2 bg-cyan-500/10 border border-cyan-500/30 text-cyan-300 text-xs font-semibold px-4 py-1.5 rounded-full mb-6">
                <span className="w-1.5 h-1.5 bg-cyan-400 rounded-full animate-pulse" />
                5-Layer protection stack · Quantum-resilient · Blockchain-ready
              </div>

              <h1 className="text-5xl md:text-6xl font-extrabold text-white leading-tight tracking-tight mb-6">
                Protect your content.
                <br />
                <span className="text-transparent bg-clip-text bg-gradient-to-r from-indigo-400 via-cyan-400 to-purple-400">
                  Control your likeness.
                </span>
              </h1>

              <p className="text-lg text-slate-400 max-w-xl leading-relaxed mb-8">
                LikenessGuard wraps your media in five independent protection layers —
                invisible watermark, ContentDNA™ fingerprint, MerkleChain™ certificate,
                cryptographic signature, and audit trail — before you post. AI-modified
                copies can't hide.
              </p>

              <div className="flex flex-col sm:flex-row items-center lg:items-start justify-center lg:justify-start gap-4">
                <Link to="/register"
                  className="inline-flex items-center gap-2 px-7 py-3.5 bg-brand-600 hover:bg-brand-500 text-white font-semibold rounded-xl shadow-lg shadow-brand-900/40 transition-all">
                  Start protecting for free <ArrowRight size={16} />
                </Link>
                <a href="#technology"
                  className="inline-flex items-center gap-2 px-7 py-3.5 border border-slate-700 hover:border-cyan-500/50 text-slate-300 hover:text-white font-semibold rounded-xl transition-all">
                  <Hash size={15} /> See the tech stack
                </a>
              </div>

              {/* Social proof */}
              <div className="flex items-center justify-center lg:justify-start gap-3 mt-8">
                <div className="flex -space-x-2">
                  {['bg-indigo-500','bg-purple-500','bg-cyan-500','bg-rose-500'].map((c, i) => (
                    <div key={i} className={`w-7 h-7 rounded-full ${c} border-2 border-slate-900 flex items-center justify-center text-white text-xs font-bold`}>
                      {String.fromCharCode(65 + i)}
                    </div>
                  ))}
                </div>
                <div className="flex items-center gap-1 text-slate-400 text-sm">
                  <div className="flex">
                    {[1,2,3,4,5].map(i => <Star key={i} size={12} className="text-amber-400 fill-amber-400" />)}
                  </div>
                  <span className="ml-1">Loved by 1,200+ creators</span>
                </div>
              </div>
            </div>

            {/* Right — 5-layer shield stack visual */}
            <div className="hidden lg:flex justify-center items-center">
              <div className="relative w-80">
                {/* Outer glow ring */}
                <div className="absolute inset-0 rounded-3xl bg-gradient-to-b from-indigo-500/20 to-purple-500/10 blur-2xl" />

                <div className="relative bg-slate-900/80 border border-slate-700/50 rounded-3xl p-6 backdrop-blur-sm space-y-2 animate-float">
                  <p className="text-xs font-bold text-slate-500 uppercase tracking-widest mb-4 text-center">Protection Stack</p>

                  {[
                    { n: 5, label: 'Audit Trail',     sub: 'SHA3-256 hash chain', c: 'from-purple-500 to-purple-700', Icon: Database },
                    { n: 4, label: 'Ed25519 Signature', sub: 'Court-admissible cert', c: 'from-amber-500 to-orange-600', Icon: Key },
                    { n: 3, label: 'MerkleChain™',    sub: 'Tamper-evident tree',  c: 'from-emerald-500 to-teal-600', Icon: GitBranch },
                    { n: 2, label: 'ContentDNA™',     sub: 'Quantum-resilient 512-bit', c: 'from-cyan-500 to-cyan-700', Icon: Fingerprint },
                    { n: 1, label: 'DWT-DCT-SVD',     sub: 'Invisible watermark',  c: 'from-indigo-500 to-indigo-700', Icon: Shield },
                  ].map(({ n, label, sub, c, Icon }) => (
                    <div key={n} className="flex items-center gap-3 bg-slate-800/60 rounded-xl px-4 py-2.5 border border-slate-700/40">
                      <div className={`w-8 h-8 rounded-lg bg-gradient-to-br ${c} flex items-center justify-center shrink-0 shadow-lg`}>
                        <Icon size={14} className="text-white" />
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="text-xs font-semibold text-slate-200">{label}</div>
                        <div className="text-[10px] text-slate-500 truncate">{sub}</div>
                      </div>
                      <div className="text-[10px] font-bold text-slate-600">L{n}</div>
                    </div>
                  ))}

                  <div className="pt-2 border-t border-slate-700/50">
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="text-slate-500">Certificate type</span>
                      <span className="text-cyan-400 font-mono">likenessguard.ownership.v2</span>
                    </div>
                    <div className="flex items-center justify-between text-[10px] mt-1">
                      <span className="text-slate-500">Merkle root</span>
                      <span className="text-emerald-400 font-mono">3f8a2c…b91e</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ── Stats bar ── */}
      <section className="bg-slate-900 border-y border-slate-800">
        <div className="max-w-5xl mx-auto px-6 py-10 grid grid-cols-2 md:grid-cols-4 gap-8 text-center">
          {STATS.map((s) => (
            <div key={s.label}>
              <div className="text-3xl font-extrabold text-white mb-1">{s.value}</div>
              <div className="text-sm text-slate-400">{s.label}</div>
            </div>
          ))}
        </div>
      </section>

      {/* ── How it works ── */}
      <section id="how-it-works" className="py-24 px-6 bg-white">
        <div className="max-w-6xl mx-auto">
          <div className="text-center mb-16">
            <span className="inline-block text-xs font-bold text-brand-600 tracking-widest uppercase bg-brand-50 border border-brand-100 px-4 py-1.5 rounded-full mb-4">
              How it works
            </span>
            <h2 className="text-4xl font-extrabold text-slate-900 mb-4">Three steps, full protection</h2>
            <p className="text-slate-500 text-lg max-w-xl mx-auto">From upload to enforcement — automated, invisible, and instant.</p>
          </div>

          <div className="grid md:grid-cols-3 gap-8">
            {STEPS.map((step, i) => (
              <div key={step.num} className="relative">
                {i < STEPS.length - 1 && (
                  <div className="hidden md:block absolute top-8 left-full w-full h-px bg-gradient-to-r from-brand-200 to-transparent z-0 -translate-y-1/2" />
                )}
                <div className="relative bg-white rounded-2xl border border-slate-100 shadow-sm p-8 hover:shadow-md hover:-translate-y-1 transition-all">
                  <div className="flex items-center gap-3 mb-5">
                    <div className="w-11 h-11 bg-brand-50 rounded-xl flex items-center justify-center">
                      <step.icon size={22} className="text-brand-600" />
                    </div>
                    <span className="text-3xl font-black text-slate-100">{step.num}</span>
                  </div>
                  <h3 className="font-bold text-slate-900 text-lg mb-2">{step.title}</h3>
                  <p className="text-slate-500 text-sm leading-relaxed">{step.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── 5-Layer Technology Stack ── */}
      <section id="technology" className="py-24 px-6 bg-gradient-to-b from-slate-950 to-slate-900 relative overflow-hidden">
        <div className="absolute inset-0 pointer-events-none">
          <div className="absolute top-20 left-1/3 w-96 h-96 bg-cyan-500/8 rounded-full blur-[120px]" />
          <div className="absolute bottom-20 right-1/4 w-72 h-72 bg-indigo-500/8 rounded-full blur-[100px]" />
          <div className="absolute inset-0 opacity-[0.025]"
            style={{ backgroundImage: 'linear-gradient(#fff 1px,transparent 1px),linear-gradient(90deg,#fff 1px,transparent 1px)', backgroundSize: '48px 48px' }} />
        </div>

        <div className="max-w-6xl mx-auto relative">
          <div className="text-center mb-16">
            <span className="inline-block text-xs font-bold text-cyan-400 tracking-widest uppercase bg-cyan-500/10 border border-cyan-500/20 px-4 py-1.5 rounded-full mb-4">
              Technology
            </span>
            <h2 className="text-4xl font-extrabold text-white mb-4">The LikenessGuard Protection Stack</h2>
            <p className="text-slate-400 text-lg max-w-2xl mx-auto">
              Five independent layers, each using different algorithms. Breaking one layer still leaves four others intact.
              No single point of failure.
            </p>
          </div>

          <div className="space-y-4">
            {PROTECTION_LAYERS.map((layer, i) => (
              <div
                key={layer.num}
                className={`relative bg-slate-900/60 border border-slate-700/50 rounded-2xl p-6 backdrop-blur-sm
                  hover:border-slate-600/80 transition-all group overflow-hidden`}
                style={{ animationDelay: `${i * 0.1}s` }}
              >
                {/* Gradient left accent */}
                <div className={`absolute left-0 top-0 bottom-0 w-1 bg-gradient-to-b ${layer.color} rounded-l-2xl`} />

                <div className="flex items-start gap-5 pl-3">
                  {/* Layer number + icon */}
                  <div className="shrink-0 flex flex-col items-center gap-2">
                    <div className={`w-12 h-12 rounded-xl bg-gradient-to-br ${layer.color} flex items-center justify-center shadow-lg ${layer.glow} shadow-md`}>
                      <layer.icon size={22} className="text-white" />
                    </div>
                    <span className="text-xs font-black text-slate-600">L{layer.num}</span>
                  </div>

                  {/* Content */}
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-3 mb-2">
                      <h3 className="font-bold text-white text-lg">{layer.name}</h3>
                      <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-slate-700/80 text-slate-300 border border-slate-600/50">
                        {layer.badge}
                      </span>
                    </div>
                    <p className="text-slate-400 text-sm leading-relaxed mb-3">{layer.desc}</p>
                    <div className="inline-flex items-center gap-1.5 text-xs font-mono text-cyan-400/80 bg-cyan-500/5 border border-cyan-500/15 px-3 py-1 rounded-full">
                      <Cpu size={10} />
                      {layer.tech}
                    </div>
                  </div>

                  {/* Check on right */}
                  <div className="hidden sm:flex shrink-0 w-7 h-7 rounded-full bg-emerald-500/10 border border-emerald-500/30 items-center justify-center">
                    <CheckCircle size={14} className="text-emerald-400" />
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Bottom callout */}
          <div className="mt-10 grid sm:grid-cols-3 gap-4">
            {[
              { icon: Hash,       label: 'Quantum-resilient', desc: 'SHA3+BLAKE2b have 128-bit post-quantum security' },
              { icon: GitBranch,  label: 'Blockchain-ready',  desc: 'Merkle roots can anchor to any public blockchain' },
              { icon: Fingerprint,label: 'Offline verifiable', desc: 'Public key published at /.well-known for anyone to check' },
            ].map(({ icon: Icon, label, desc }) => (
              <div key={label} className="bg-slate-800/40 border border-slate-700/40 rounded-xl p-5 text-center">
                <div className="w-10 h-10 rounded-lg bg-slate-700/60 flex items-center justify-center mx-auto mb-3">
                  <Icon size={18} className="text-cyan-400" />
                </div>
                <div className="font-semibold text-white text-sm mb-1">{label}</div>
                <div className="text-slate-400 text-xs">{desc}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── Features ── */}
      <section id="features" className="py-24 px-6 bg-slate-50">
        <div className="max-w-6xl mx-auto">
          <div className="text-center mb-16">
            <span className="inline-block text-xs font-bold text-brand-600 tracking-widest uppercase bg-brand-50 border border-brand-100 px-4 py-1.5 rounded-full mb-4">
              Features
            </span>
            <h2 className="text-4xl font-extrabold text-slate-900 mb-4">Everything you need to stay in control</h2>
            <p className="text-slate-500 text-lg max-w-xl mx-auto">
              Built for individual creators and platforms alike — no lawyers, no manual takedowns.
            </p>
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6">
            {FEATURES.map((f) => (
              <div key={f.title} className="bg-white rounded-2xl border border-slate-100 p-7 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all">
                <div className={`w-11 h-11 rounded-xl flex items-center justify-center mb-4 ${f.color}`}>
                  <f.icon size={20} />
                </div>
                <h3 className="font-bold text-slate-900 mb-2">{f.title}</h3>
                <p className="text-slate-500 text-sm leading-relaxed">{f.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── Platforms ── */}
      <section id="platforms" className="py-20 px-6 bg-white">
        <div className="max-w-4xl mx-auto text-center">
          <span className="inline-block text-xs font-bold text-brand-600 tracking-widest uppercase bg-brand-50 border border-brand-100 px-4 py-1.5 rounded-full mb-4">
            Platforms
          </span>
          <h2 className="text-3xl font-extrabold text-slate-900 mb-4">Every major platform, one dashboard</h2>
          <p className="text-slate-500 mb-12 max-w-lg mx-auto">
            Monitoring runs continuously across all platforms. New matches surface in your dashboard within minutes.
          </p>

          <div className="grid grid-cols-3 md:grid-cols-6 gap-4">
            {PLATFORMS.map(({ label, Icon, color, bg }) => (
              <div key={label} className="flex flex-col items-center gap-2 group">
                <div className={`w-14 h-14 rounded-2xl ${bg} flex items-center justify-center shadow-sm group-hover:-translate-y-1 transition-transform`}>
                  <Icon size={24} className={color} />
                </div>
                <span className="text-xs font-medium text-slate-600">{label}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── Pricing ── */}
      <section id="pricing" className="py-24 px-6 bg-slate-50">
        <div className="max-w-5xl mx-auto">
          <div className="text-center mb-16">
            <span className="inline-block text-xs font-bold text-brand-600 tracking-widest uppercase bg-brand-50 border border-brand-100 px-4 py-1.5 rounded-full mb-4">
              Pricing
            </span>
            <h2 className="text-4xl font-extrabold text-slate-900 mb-4">Simple, transparent pricing</h2>
            <p className="text-slate-500 text-lg max-w-lg mx-auto">
              Start for free. Upgrade when your content library grows.
            </p>
          </div>

          <div className="grid md:grid-cols-3 gap-6">
            {PRICING.map((plan) => (
              <div key={plan.name}
                className={`relative bg-white rounded-2xl border p-8 ${plan.color} ${plan.badge ? 'shadow-xl shadow-brand-500/10' : 'shadow-sm'} flex flex-col`}>
                {plan.badge && (
                  <div className="absolute -top-3 left-1/2 -translate-x-1/2 bg-brand-600 text-white text-xs font-bold px-4 py-1 rounded-full">
                    {plan.badge}
                  </div>
                )}
                <div className="mb-6">
                  <div className="text-sm font-semibold text-slate-600 mb-1">{plan.name}</div>
                  <div className="flex items-end gap-1">
                    <span className="text-4xl font-black text-slate-900">{plan.price}</span>
                    <span className="text-slate-400 text-sm mb-1">/{plan.sub}</span>
                  </div>
                </div>

                <ul className="space-y-2.5 mb-6 flex-1">
                  {plan.features.map((f) => (
                    <li key={f} className="flex items-start gap-2 text-sm text-slate-700">
                      <CheckCircle size={14} className="text-emerald-500 mt-0.5 shrink-0" />
                      {f}
                    </li>
                  ))}
                  {plan.missing.map((f) => (
                    <li key={f} className="flex items-start gap-2 text-sm text-slate-400 line-through">
                      <div className="w-3.5 h-3.5 mt-0.5 shrink-0 rounded-full border border-slate-200" />
                      {f}
                    </li>
                  ))}
                </ul>

                <Link to="/register"
                  className={`w-full text-center py-2.5 rounded-xl font-semibold text-sm transition-all
                    ${plan.btn === 'btn-primary'
                      ? 'bg-brand-600 hover:bg-brand-700 text-white shadow-sm'
                      : 'border border-slate-300 text-slate-700 hover:bg-slate-50'
                    }`}>
                  Get started
                </Link>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── Testimonials ── */}
      <section className="py-24 px-6 bg-white">
        <div className="max-w-5xl mx-auto">
          <div className="text-center mb-14">
            <span className="inline-block text-xs font-bold text-brand-600 tracking-widest uppercase bg-brand-50 border border-brand-100 px-4 py-1.5 rounded-full mb-4">
              Testimonials
            </span>
            <h2 className="text-4xl font-extrabold text-slate-900">Creators trust LikenessGuard</h2>
          </div>

          <div className="grid md:grid-cols-3 gap-6">
            {TESTIMONIALS.map((t) => (
              <div key={t.name} className="bg-slate-50 rounded-2xl border border-slate-100 p-7 hover:shadow-md transition-shadow">
                <div className="flex mb-4">
                  {[1,2,3,4,5].map(i => <Star key={i} size={14} className="text-amber-400 fill-amber-400" />)}
                </div>
                <p className="text-slate-700 text-sm leading-relaxed mb-5 italic">"{t.text}"</p>
                <div>
                  <div className="font-semibold text-slate-900 text-sm">{t.name}</div>
                  <div className="text-slate-400 text-xs">{t.role}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── CTA ── */}
      <section className="py-24 px-6 bg-gradient-to-br from-slate-950 via-brand-900/40 to-slate-950 relative overflow-hidden">
        <div className="absolute inset-0 pointer-events-none">
          <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[500px] h-[500px] bg-brand-600/20 rounded-full blur-[120px]" />
        </div>
        <div className="max-w-2xl mx-auto text-center relative">
          <h2 className="text-4xl font-extrabold text-white mb-5">Your content deserves the best protection</h2>
          <p className="text-slate-400 text-lg mb-8">
            Start for free. Protect your first five items in under two minutes.
            No credit card required.
          </p>
          <Link to="/register"
            className="inline-flex items-center gap-2 px-8 py-4 bg-brand-600 hover:bg-brand-500 text-white font-bold rounded-xl shadow-xl shadow-brand-900/50 transition-all text-lg">
            Start protecting now <ChevronRight size={20} />
          </Link>
        </div>
      </section>

      {/* ── Footer ── */}
      <footer className="bg-slate-950 border-t border-slate-800 py-12 px-6">
        <div className="max-w-6xl mx-auto">
          <div className="flex flex-col md:flex-row items-center md:items-start justify-between gap-8">
            {/* Brand */}
            <div className="text-center md:text-left">
              <div className="flex items-center gap-2.5 justify-center md:justify-start mb-3">
                <div className="w-7 h-7 bg-brand-600 rounded-lg flex items-center justify-center">
                  <Shield size={14} className="text-white" />
                </div>
                <span className="font-bold text-white">LikenessGuard</span>
              </div>
              <p className="text-slate-500 text-sm max-w-xs">
                5-layer content protection: watermark, ContentDNA™, MerkleChain™, cryptographic signing, and audit trail.
              </p>
            </div>

            {/* Links */}
            <div className="grid grid-cols-2 gap-x-16 gap-y-2 text-sm text-slate-400">
              {[
                ['How it works', '#how-it-works'],
                ['Technology',   '#technology'],
                ['Pricing',      '#pricing'],
                ['Sign in',      '/login'],
                ['Get started',  '/register'],
                ['API docs',     '#'],
              ].map(([label, href]) => (
                href.startsWith('#') || href.startsWith('http')
                  ? <a key={label} href={href} className="hover:text-slate-200 transition-colors">{label}</a>
                  : <Link key={label} to={href} className="hover:text-slate-200 transition-colors">{label}</Link>
              ))}
            </div>
          </div>

          <div className="mt-10 pt-6 border-t border-slate-800 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-600">
            <span>© {new Date().getFullYear()} LikenessGuard. All rights reserved.</span>
            <span className="flex items-center gap-1.5">
              <Lock size={10} /> Ed25519 · ContentDNA™ · MerkleChain™ · 5-Layer protection
            </span>
          </div>
        </div>
      </footer>

    </div>
  )
}
