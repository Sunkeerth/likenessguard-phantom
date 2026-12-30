import { useEffect, useRef, useState } from 'react'
import { Bot, Send, Mic, MicOff, X, Volume2, VolumeX, Sparkles } from 'lucide-react'
import { chatWithAgent, type ChatMessage } from '../../api/agent'

// The Web Speech API has no official TS lib types; feature-detect and treat it as `any`.
const SpeechRecognitionCtor: any =
  (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition ?? null

export default function ChatWidget() {
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState<ChatMessage[]>([
    { role: 'assistant', content: "Hi! I'm the LikenessGuard agent assistant. Ask me what's pending, what's protected, or what the agent has been doing." },
  ])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [listening, setListening] = useState(false)
  const [voiceMode, setVoiceMode] = useState(false)
  const recognitionRef = useRef<any>(null)
  const voiceModeRef = useRef(false)
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, open])

  // Closing the widget with voice mode still on would leave the mic listening
  // in the background with no visible control to stop it — shut it down.
  useEffect(() => {
    if (!open) stopVoiceMode()
  }, [open])

  const startListening = () => {
    if (!SpeechRecognitionCtor || recognitionRef.current) return
    const rec = new SpeechRecognitionCtor()
    rec.lang = 'en-US'
    rec.interimResults = false
    rec.maxAlternatives = 1
    rec.onresult = (e: any) => {
      const transcript = e.results[0]?.[0]?.transcript ?? ''
      if (transcript) send(transcript)
    }
    rec.onend = () => {
      recognitionRef.current = null
      setListening(false)
    }
    rec.onerror = () => {
      recognitionRef.current = null
      setListening(false)
    }
    recognitionRef.current = rec
    setListening(true)
    rec.start()
  }

  const stopVoiceMode = () => {
    voiceModeRef.current = false
    setVoiceMode(false)
    window.speechSynthesis.cancel()
    recognitionRef.current?.stop()
  }

  const toggleVoiceMode = () => {
    if (voiceMode) {
      stopVoiceMode()
    } else {
      voiceModeRef.current = true
      setVoiceMode(true)
      startListening()
    }
  }

  const speak = (text: string) => {
    if (!voiceModeRef.current || !('speechSynthesis' in window)) return
    window.speechSynthesis.cancel()
    const u = new SpeechSynthesisUtterance(text)
    u.rate = 1.02
    // Hands-free loop: once the spoken reply finishes, start listening again
    // automatically — no need to click the mic between turns.
    u.onend = () => { if (voiceModeRef.current) startListening() }
    window.speechSynthesis.speak(u)
  }

  const send = async (text: string) => {
    const trimmed = text.trim()
    if (!trimmed || sending) return
    const history = messages.slice(-6) // prior turns only — the new message is sent separately
    setMessages((m) => [...m, { role: 'user', content: trimmed }])
    setInput('')
    setSending(true)
    try {
      const res = await chatWithAgent(trimmed, history)
      setMessages((m) => [...m, { role: 'assistant', content: res.reply }])
      speak(res.reply)
    } catch {
      setMessages((m) => [...m, { role: 'assistant', content: "Sorry, I couldn't reach the agent just now — try again in a moment." }])
    } finally {
      setSending(false)
    }
  }

  // One-shot dictation (used outside voice mode): speak one question, mic
  // stops itself after the result — distinct from the hands-free loop above.
  const toggleMic = () => {
    if (!SpeechRecognitionCtor) return
    if (listening) recognitionRef.current?.stop()
    else startListening()
  }

  return (
    <div className="fixed bottom-6 right-6 z-40">
      {open && (
        <div className="mb-3 w-96 h-[520px] card shadow-hover flex flex-col overflow-hidden animate-fade-up">
          {/* Header */}
          <div className="bg-gradient-to-br from-purple-600 to-indigo-700 px-4 py-3.5 flex items-center gap-3">
            <div className="w-8 h-8 bg-white/15 rounded-lg flex items-center justify-center shrink-0">
              <Bot size={17} className="text-white" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-white text-sm font-semibold leading-none">Agent AI Assistant</div>
              <div className="text-white/70 text-xs mt-0.5">Ask about your cases &amp; protection</div>
            </div>
            <button
              onClick={toggleVoiceMode}
              title={voiceMode ? 'Hands-free voice mode on — click to stop' : 'Click for hands-free voice mode'}
              className={`transition-colors p-1 ${voiceMode ? 'text-white' : 'text-white/70 hover:text-white'}`}
            >
              {voiceMode ? <Volume2 size={16} className="animate-pulse" /> : <VolumeX size={16} />}
            </button>
            <button onClick={() => setOpen(false)} className="text-white/70 hover:text-white transition-colors p-1">
              <X size={16} />
            </button>
          </div>

          {/* Messages */}
          <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-4 space-y-3 bg-slate-50">
            {messages.map((m, i) => (
              <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div className={`max-w-[80%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
                  m.role === 'user' ? 'bg-brand-600 text-white rounded-br-sm' : 'bg-white border border-slate-200 text-slate-700 rounded-bl-sm'
                }`}>
                  {m.content}
                </div>
              </div>
            ))}
            {sending && (
              <div className="flex justify-start">
                <div className="bg-white border border-slate-200 rounded-2xl rounded-bl-sm px-3.5 py-2.5 flex gap-1">
                  <span className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                  <span className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                  <span className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                </div>
              </div>
            )}
          </div>

          {/* Quick prompts */}
          <div className="px-3 pt-2 flex gap-1.5 flex-wrap bg-white border-t border-slate-100">
            {["What's pending?", 'Is the agent working?', "What's protected?"].map((q) => (
              <button key={q} onClick={() => send(q)} className="text-xs px-2.5 py-1 rounded-full bg-slate-100 text-slate-600 hover:bg-slate-200 transition-colors">
                {q}
              </button>
            ))}
          </div>

          {/* Input */}
          <div className="p-3 bg-white flex items-center gap-2">
            {SpeechRecognitionCtor && (
              <button
                onClick={toggleMic}
                title={listening ? 'Stop listening' : 'Speak your question'}
                className={`w-9 h-9 rounded-lg flex items-center justify-center shrink-0 transition-colors ${
                  listening ? 'bg-red-500 text-white animate-pulse' : 'bg-slate-100 text-slate-500 hover:bg-slate-200'
                }`}
              >
                {listening ? <MicOff size={15} /> : <Mic size={15} />}
              </button>
            )}
            <input
              className="input flex-1 text-sm"
              placeholder={listening ? 'Listening…' : 'Ask the agent…'}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && send(input)}
              disabled={sending}
            />
            <button onClick={() => send(input)} disabled={!input.trim() || sending} className="w-9 h-9 rounded-lg bg-brand-600 text-white flex items-center justify-center shrink-0 hover:bg-brand-700 disabled:opacity-40 transition-colors">
              <Send size={15} />
            </button>
          </div>
        </div>
      )}

      {/* Launcher */}
      <button
        onClick={() => setOpen((v) => !v)}
        className="w-14 h-14 rounded-full bg-gradient-to-br from-purple-600 to-indigo-700 shadow-hover flex items-center justify-center text-white hover:scale-105 transition-transform relative"
        title="Chat with the Agent AI"
      >
        {open ? <X size={22} /> : <Sparkles size={22} />}
        {!open && <span className="absolute inset-0 rounded-full animate-pulse-ring bg-indigo-500/40 -z-10" />}
      </button>
    </div>
  )
}
