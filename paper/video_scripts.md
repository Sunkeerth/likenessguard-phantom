# LikenessGuard — 1-minute video scripts (one per QR code)

How to use this: record screen capture + voiceover (or feed the "Narration"
column to a text-to-speech / AI video tool, and use "On screen" as your
shot list). Each is ~60s at a natural speaking pace (~150 wpm, ~150 words).
Once a clip is uploaded to Drive (Anyone with the link can view), paste the
share link into the matching `\vid...` macro near the top of `main.tex`.

---

## 1. `\vidOverview` — "What is LikenessGuard" (2-min slot, cut to 60s)

**Problem it has to land:** nothing in a photo or video tells an AI tool
"ask before you use me," and by the time you notice a deepfake or a stolen
repost, the damage is done.

**On screen:** your face/logo → a split screen of "original photo" vs. a
face-swapped fake of it → the LikenessGuard dashboard home page.

**Narration:**
- (0:00–0:10) "Anyone can take your photo or video today and run it through
  an AI tool — face-swap it, train a model on it, repost it — and you'd
  never know until it's already out there."
- (0:10–0:25) "LikenessGuard flips that. The moment you protect a file, it
  gets a cryptographic seal — seven independent layers — that proves it's
  yours, offline, forever."
- (0:25–0:45) "After that, any AI tool or platform that wants to use it has
  to ask first. My system calls this a consent gate. If it doesn't ask, it
  has no excuse — the proof it should have checked is public."
- (0:45–0:60) "A background agent keeps the whole thing running itself —
  reviewing cases, chasing stale requests — so nothing just sits there
  unanswered. That's LikenessGuard: seal once, check every time."

---

## 2. `\vidSolution` — Problem → mechanism mapping (90s slot, cut to 60s)

**Problem it has to land:** three distinct failures (weak proof, reactive
enforcement, no machine-checkable consent signal) each need a different
fix — this isn't "one feature," it's three.

**On screen:** Table I from the paper (problem → mechanism → why), built up
row by row as you narrate it; end on the one-line summary.

**Narration:**
- (0:00–0:12) "Three separate problems, three separate fixes. First: proof
  of priority is weak — a screenshot or a timestamp is easy to dispute.
  My fix is PHANTOM, a seven-layer signed certificate made the instant you
  register a file."
- (0:12–0:24) "Second: enforcement is reactive — takedowns happen after the
  damage. My fix is the consent gate — the caller has to check *before*
  acting, and silence defaults to denied, not allowed."
- (0:24–0:38) "Third: there was no standard way for an AI tool to even ask.
  So I built one REST contract — the AI-Use Gate — any face-swap app, any
  style-transfer tool, any training pipeline can call it."
- (0:38–0:60) "And because pending requests rot if nobody's watching, a
  closed-loop agent triages the backlog on its own. Seal once. Check every
  time. Decide automatically when no human has."

---

## 3. `\vidArchitecture` — End-to-end pipeline walkthrough

**Problem it has to land:** make the whole system "click" as one pipeline,
not a pile of separate features — this is the figure people will screenshot.

**On screen:** Figure 1's TikZ pipeline (Owner → Protect API → PHANTOM →
Certificate → Consent Gates → AI Tool/Platform caller ↔ gate check loop →
Agent underneath), animated left to right in sync with narration.

**Narration:**
- (0:00–0:12) "Here's the whole system in one picture. An owner uploads a
  file once. It goes through the Protect API — that's the optional anti-AI
  cloak plus the invisible watermark."
- (0:12–0:26) "Then it's sealed by PHANTOM — seven cryptographic layers —
  and a signed, Merkle-rooted certificate comes out the other side. That
  certificate is the proof that outlives any single platform."
- (0:26–0:42) "From then on, any AI tool or platform that wants to touch
  content matching that certificate has to call a consent gate first —
  check, get hold or approved or denied, and only proceed on approved."
- (0:42–0:60) "Underneath all of it, a closed-loop agent watches the gates
  and the case queue, so pending decisions don't just sit there forever.
  One pipeline, sealed once, enforced every time."

---

## 4. `\vidPhantom` — The 7-layer seal, computed and verified

**Problem it has to land:** "why seven layers and not one hash" — show that
each layer defends something the others don't, so breaking the certificate
means breaking all seven at once.

**On screen:** Figure 2's seven stacked layer blocks (L1–L7), highlighted
one at a time as you name them; cut to the `content_dna.py` XOR-fusion
listing for ~5 seconds on Layer 1.

**Narration:**
- (0:00–0:10) "Why seven layers instead of one hash? Because one hash
  breaks in one way. Seven independent layers mean an attacker has to
  defeat all of them at once."
- (0:10–0:22) "Layer 1, ContentDNA: three different hashes — SHA3, BLAKE2,
  and a sampled SHA3-512 — XOR-fused into one 512-bit fingerprint. Layer 2:
  a perceptual hash that survives resizing and recompression."
- (0:22–0:36) "Layer 3 Merkle-seals video frame by frame. Layer 4 chains
  six manifest fields — mark ID, hashes, your usage terms, timestamp,
  account — into one root. Any single field changes, the root breaks."
- (0:36–0:50) "Layer 5 is a zero-knowledge Schnorr proof — I can prove
  ownership without revealing my secret. Layer 6 is an Ed25519 signature
  over everything. Layer 7 anchors the root as a timestamp commitment."
- (0:50–0:60) "Seven layers, one certificate, verifiable completely
  offline — no server has to vouch for it."

---

## 5. `\vidGate` — The three consent-gate variants

**Problem it has to land:** these are three flavors of the *same* idea
(check first, default to denied), not three unrelated features.

**On screen:** Figure 3's gate state machine (check → hold → approved/
denied), then a quick cut showing the Allow/Block notification UI.

**Narration:**
- (0:00–0:12) "Every gate in LikenessGuard shares one state machine: a
  caller checks, and if there's a match, it holds — the owner gets
  notified — and only an explicit Allow moves it to approved. Silence, or
  a 72-hour timeout, resolves to denied. Never the other way."
- (0:12–0:26) "The Publish Gate is for platforms about to post something —
  it diffs what changed so I can tell a plain repost from an AI-edited
  one."
- (0:26–0:40) "The Likeness Consent API is for face-swap and avatar tools —
  it matches a face embedding against my enrolled template, and the caller
  never even learns whose face it matched, just the decision."
- (0:40–0:60) "And the AI-Use Gate generalizes it to any operation —
  inpainting, style transfer, training — one REST call, same contract:
  check first, proceed only on approved. That's the whole trick."

---

## 6. `\vidAgent` — Watching the closed-loop agent triage

**Problem it has to land:** this isn't a cron job that just "runs" — it
decides, logs its reasoning, and degrades gracefully with zero API cost if
you don't want to pay for an LLM.

**On screen:** screen-record the real Agent AI dashboard page running a
cycle — show a pending case queue shrinking, then open one `AgentTask` row
to show its logged reasoning + confidence score.

**Narration:**
- (0:00–0:12) "This is the part that keeps LikenessGuard from silently
  rotting. Every 30 minutes, the agent scans for stale cases, old usage
  requests, and certificates that need regenerating."
- (0:12–0:26) "For each one, it asks a 'brain' to pick one tool — review a
  case, auto-deny a usage request, regenerate a certificate, or skip it.
  It tries Claude first, then a free Groq model, and if neither key is
  set, falls back to a fully deterministic rules engine — zero API cost."
- (0:26–0:42) "Whatever it picks, it logs the action, its stated reasoning,
  and a confidence score — right here — so every automatic decision is
  auditable after the fact."
- (0:42–0:60) "That's the closed loop: it doesn't just cycle, it watches
  how its own past decisions held up and adjusts its thresholds — so it
  gets more conservative or more confident based on real outcomes, not a
  hardcoded guess."

---

## 7. `\vidStack` — Tech stack tour

**Problem it has to land:** every layer is swappable — this is an
architecture decision, not just a list of logos.

**On screen:** Figure 4's five stacked tiers (Frontend → API → Data →
Vector/ML → Cryptographic core), highlighted top to bottom; quick cuts to
the actual React dashboard, a FastAPI `/docs` page, and the Qdrant console.

**Narration:**
- (0:00–0:10) "Five layers, top to bottom, and each one only depends on
  the contract of the layer below it — so any layer is swappable."
- (0:10–0:22) "On top: React, TypeScript, Vite, Tailwind — the owner's
  dashboard, where you approve or block requests. Below that: FastAPI —
  async Python, with the AI-Use Gate's whole contract auto-documented."
- (0:22–0:36) "Data layer is plain SQLAlchemy — SQLite in dev, Postgres in
  production, no code change. Vector layer is Qdrant, holding face
  embeddings and fingerprints, plus open Hugging Face models for deepfake
  screening."
- (0:36–0:60) "And at the bottom, the cryptographic core — SHA-3, BLAKE2,
  Ed25519, Schnorr — that's what actually makes the PHANTOM certificate
  trustworthy. Swap any tier, the contract above it never notices."

---

## 8. `\vidDemo` — Full live demo (protect → detect → gate → decide)

**Problem it has to land:** prove the whole promise end-to-end with a real
account, not slides — this is the "show, don't tell" video.

**On screen:** real screen recording, in order: (1) Protect & Post a photo/
video, watch the certificate appear; (2) from a second "attacker" account
or browser profile, try to post/edit a copy of that same file through a
gate-checking flow; (3) the owner's dashboard gets the notification;
(4) click Allow or Block live; (5) show the request resolve in real time.

**Narration:**
- (0:00–0:10) "No slides this time — this is the real app. I protect this
  photo once." *(upload, show certificate fields appear)*
- (0:10–0:25) "Now, as a completely different user, I try to use a copy of
  that same photo through an AI tool." *(switch account, submit through
  the AI-Use Gate)*
- (0:25–0:40) "Watch — it doesn't go through. It holds, and the real
  owner — me — gets notified right here." *(cut back to owner dashboard,
  notification appears)*
- (0:40–0:55) "I decide. Block." *(click Block)* "And back on the other
  side, that request is now denied — the AI tool gets nothing."
- (0:55–0:60) "That's the whole loop, end to end, live."

---

## 9. `\vidLocalGuard` — Local Guard: the consent gate blocking, then unblocking

**Problem it has to land:** this is a *new* surface (your own stored data,
not published content) protected by the *same* ask-first pattern as the
gates — and the honest version of the pitch ("no AI can enter"), not the
literal hardware claim.

**On screen:** Table from \S\ref{sec:localguard} (pitch layer → real
mechanism), then a real terminal/API run: an automated caller blocked,
the pending request visible at `GET /api/v1/local-guard/pending`, an
approval via `POST /.../decide`, the caller unblocking.

**Narration:**
- (0:00–0:12) "Here's a different surface: not content I've published, but
  data already sitting in my own database — notes, names, anything
  personal. I built a gate for that too."
- (0:12–0:26) "I want to be upfront about the pitch here. 'Hardware-level,
  no AI can ever get in' sounds great, but no software can actually do
  that — anything with the same privileges as this process can still reach
  its memory or its disk. I'm not going to claim otherwise."
- (0:26–0:42) "What's real: every decrypt goes through one gate. A human,
  already logged in, passes straight through. An automated caller —
  watch — blocks right here, waiting." *(show the pending request)*
- (0:42–0:60) "Only when I approve it — right now — does it unblock and get
  the data. No answer in five minutes, and it's denied automatically. One
  choke point, one rule: ask first, every time."

---

## 10. `\vidAgentLive` — Watching the agent's own decision graph, live

**Problem it has to land:** the agent isn't a black box you audit after the
fact anymore — you can watch each decision as the graph makes it.

**On screen:** the `/agent` page's two new panels: the live WebSocket feed
(cycle started → task found → decision made → cycle completed scrolling in
real time after clicking "Run now") and the static LangGraph pipeline
diagram next to it.

**Narration:**
- (0:00–0:12) "Before, I could only read what the agent did after it did
  it — a row in a table. Now I can watch it decide, live, as it happens."
- (0:12–0:26) "The brain itself is now an explicit graph, not one opaque
  prompt — assess the task, pick a tool, validate it's one of the four
  it's allowed, act. Each stage is named and logged on its own."
- (0:26–0:45) "Watch — I click Run now, and every stage streams in right
  here over a WebSocket: cycle started, task found, decision made, cycle
  completed." *(trigger a run, point at each event as it appears)*
- (0:45–0:60) "That's the difference between trusting an audit log and
  actually watching the thing think — same agent, same decisions, just
  nothing hidden between them anymore."

---

### Recording notes
- Keep each clip near 60s — the QR boxes are sized for a quick scan, not a
  sit-down watch; longer clips should still *open* with the first 10–15s
  above so a skimmer gets the point even if they bail early.
- Reuse one consistent intro shot (your face or the LikenessGuard logo) for
  all 10 so the series feels like one production, not ten unrelated clips.
- After uploading each to Drive, set sharing to "Anyone with the link,
  Viewer" — the QR codes are static and unauthenticated, so a locked-down
  link will show viewers an access-denied page instead of your video.
- **File naming, part-wise, as actually built**: rather than one file per
  macro, the 5 topics above (Problem/Overview, Solution, Architecture,
  Agent AI, Protection) were produced as 5 files —
  `01_overview.mp4`, `02_solution.mp4`, `03_architecture.mp4`,
  `04_agent.mp4`, `05_protection.mp4` — each covering the macros whose
  content it narrates (`\vidArchitecture`/`\vidPhantom`/`\vidStack` all
  point at `03_architecture.mp4`; `\vidGate`/`\vidLocalGuard`/`\vidDemo` all
  point at `05_protection.mp4`; `\vidAgent`/`\vidAgentLive` both point at
  `04_agent.mp4`). See `paper/videos/` and `paper/README.md` §2 for the
  full macro-to-file mapping and the real, live Drive links.
- **How these were actually produced**: not screen-recorded — Claude has no
  tool that captures motion/audio to disk directly. Instead, each video was
  rendered entirely locally and for free: narration via `edge-tts`
  (Microsoft Edge's online neural TTS, no API key), title/diagram frames
  drawn with Pillow (PIL) at 1920x1080 to match this script's beats and
  timing, assembled into a video with burned-in captions via `ffmpeg`. This
  was the fallback after InVideo's paid credit generation proved too
  expensive; the result is a narrated, captioned 1080p explainer per topic,
  not a recording of the live app UI. A real screen-recording (driving the
  live app in the built-in browser, capturing a timestamped screenshot per
  beat) remains an option for a future, more visual revision — ask for it
  explicitly if you want the dashboard itself on screen instead of diagrams.
