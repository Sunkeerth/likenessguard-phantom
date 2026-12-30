# LikenessGuard IEEE paper — Overleaf setup

This folder is a self-contained Overleaf project: `main.tex` + `references.bib`.
No image files are required to compile — all diagrams are drawn with TikZ and
all "watch the demo" boxes are native QR codes (via the `qrcode` package), not
images, so nothing is missing when you first open it.

> **Your existing Overleaf project** (`overleaf.com/project/6b1cb3f96ca040383ae4c7b7`)
> is the default blank Overleaf scaffold (`\documentclass{article}`, empty
> `\section{Introduction}`) — not based on `IEEEtran` and with no real content.
> Overleaf's in-browser editor blocks programmatic clipboard paste, so the
> fastest path is: open your project → select all in `main.tex` → delete →
> paste this file's contents in by hand (Ctrl+V works fine when **you** do it
> from your own clipboard) → do the same for `references.bib`.

## Open it in Overleaf

1. Zip this `paper/` folder (just `main.tex` and `references.bib`).
2. Overleaf → **New Project → Upload Project** → upload the zip (or paste
   `main.tex` into your existing project, per the note above).
3. Overleaf already has the `IEEEtran`, `tikz`, `qrcode`, `listings`,
   `booktabs`, `eso-pic`, and `hyperref` packages — nothing extra to install.
4. Set the compiler to **pdfLaTeX** (Menu → Compiler). Recompile.

## Before you submit — checklist

### 1. Byline
Already filled in with your details (Sunkeerth / Software Developer /
Independent Researcher / Karnataka, India / sunkeerthyalpi@gmail.com). Edit
the `\author{...}` block near the top of `main.tex` if anything needs to change.

### 2. The 5 real videos are recorded, uploaded, and already wired in
All five AI-narrated videos exist and are live — built with a 100% free,
local pipeline (edge-tts for narration + Pillow for frames + ffmpeg for
assembly and burned-in captions, see `paper/videos/` and the build scripts
in the project scratchpad) and uploaded to a public Drive folder
(`likenessguard/paper/videos/`, "Anyone with the link" sharing). The 10
`\vid...` macros near the top of `main.tex` already point at the real file
IDs — nothing left to swap:

| File | Macro(s) it fills | Where it appears |
|---|---|---|
| `01_overview.mp4` | `\vidOverview` | Top of paper, after keywords |
| `02_solution.mp4` | `\vidSolution` | Start of §II (Proposed Solution) |
| `03_architecture.mp4` | `\vidArchitecture`, `\vidPhantom`, `\vidStack` | §V Architecture, §VI PHANTOM, §X Stack |
| `04_agent.mp4` | `\vidAgent`, `\vidAgentLive` | §IX Closed-Loop Agent (two call-outs: pipeline + live feed) |
| `05_protection.mp4` | `\vidGate`, `\vidLocalGuard`, `\vidDemo` | §VII Gates, §VIII Local Guard, end of paper + every-page corner stamp |

#### A 6th video — `ui_walkthrough.mp4` — recorded, uploaded, and wired in
`paper/UI_walkthrough/ui_walkthrough.mp4` is a dedicated, 9-step tutorial made
entirely of real captured screens of the running app (no icons/diagrams) —
landing page, sign-up, dashboard, Protect & Post, My Content, Cases, the
Publish Gate decision screen, and the Agent AI dashboard with its live feed.
`main.tex` has the `\vidUIWalkthrough` macro and its call-out wired in, right
after the overview video at the top of the paper, already pointing at the
real uploaded file (in its own `UI_walkthrough` Drive folder, "Anyone with
the link" sharing) — nothing left to swap.

One video can legitimately cover several macros — the viewer just lands on
a different point in the same explainer. If you'd rather give each macro
its own dedicated clip, record more and swap only that line, e.g.:

```latex
\newcommand{\vidPhantom}{https://drive.google.com/file/d/XXXXXXXXXXXXXXXX/view}
```

Purely background/legal sections (Related Work, Threat Model, Limitations,
Copyright, Future Work, Conclusion) were left without a QR call-out
deliberately — there's no demo footage that naturally belongs there, and real
papers don't force a video link onto every section.

> Drive's direct file-view links sometimes interstitial-redirect on first
> scan. All five files already live in one shared Drive folder, so if you'd
> rather point viewers at the folder itself instead of per-file links, that
> works too — same macros, same swap.

### 3. Every page is now scannable, not just section starts
You asked for a QR code reachable from *every* page, not only the section-
opening ones. A code tied to specific page content isn't something LaTeX can
do reliably — page breaks shift every time you edit a sentence, so "page 4's
QR" would silently point at the wrong thing after your next edit. The
maintainable, honest version of what you asked for: a small constant QR
stamp (driven by `\pageqrstamp`, registered once via `\AddToShipoutPictureFG`
near the top of `main.tex`) is now glued to the bottom-right corner of **every
single page**, linking to `\vidDemo` — so a reader can scan from wherever they
are and land on the overview/demo video. The bigger `\videoqr` boxes still
stay as the topic-specific deep dives (solution, architecture, PHANTOM,
gates, Local Guard, agent, stack, etc.).

- To change what the corner stamp links to, edit `\vidDemo` once — every page
  updates automatically on next compile.
- If it visually overlaps your text or footer on a page (dense two-column
  IEEE layouts can be tight), nudge the two offset values
  `\hspace*{-1.35cm}` / `\raisebox{0.95cm}` right above `\begin{document}`,
  or shrink `\qrcode[height=0.68cm]{...}` further.
- To turn it off entirely, comment out the `\AddToShipoutPictureFG{...}` block.

### 4. Real code listings, not just diagrams
Four professionally-styled code listings (syntax highlighting, line numbers,
captions — via the `listings` package, styled in the `lgcode` block near the
top of `main.tex`) are now in the paper, sourced directly from your actual
implementation rather than invented pseudocode:
- **Listing 1** (§VI, ContentDNA) — the real XOR-fusion step from
  `backend/app/services/content_dna.py`.
- **Listing 2** (§VII, AI-Use Gate) — a simplified excerpt of the decision path
  from `backend/app/services/ai_use_flow.py` (the production version also
  reuses a still-valid prior answer and writes an audit log entry; both are
  noted as omitted for space in the caption, not silently dropped).
- **Listing 3** (§VIII, Local Guard) — the real approval-gate function from
  `backend/app/services/encryption/consent_gate.py`: a human caller passes
  straight through, an automated one blocks until a live decision or a
  timeout.
- **Listing 4** (§IX, Closed-Loop Agent) — the approval-threshold half of the
  self-tuning step from `backend/app/services/agent/agent_tuning.py`: how a
  staff override rate nudges `auto_review_threshold` up or down, clamped and
  rate-limited so it drifts rather than swings.

Add more the same way: `\begin{lstlisting}[caption={...}, label={lst:x}]` —
the global style applies automatically.

### 5. New sections since the first draft
- **§II Proposed Solution** — an explicit problem → mechanism mapping table,
  right after the Introduction, so a reviewer sees in one table which part of
  LikenessGuard answers which problem.
- **§V System Architecture** — the pipeline figure is now a full-width,
  icon-illustrated vector diagram (`figure*`, Fig.~\ref{fig:arch}) instead of
  a single-column box diagram — still 100% native TikZ (no image files to
  upload), so it stays crisp at any size and compiles with zero extra setup.
- **§VIII Local Guard** (new) — a consent-gated access-control layer for an
  owner's own stored data, not just published content: an automated caller
  must get a live human approval, per request, before a guarded field
  decrypts. Section explicitly separates the sellable pitch ("hardware-
  level, no AI can enter") from the real, software-only mechanism, with a
  pitch-layer → real-mechanism table and a worked request/approve trace.
- **§VI Layer 6** is now a hybrid Ed25519 + ML-DSA-65 (FIPS 204 /
  CRYSTALS-Dilithium) signature — the lattice-based migration the first
  draft only listed as future work is implemented; Layer 5's ZK proof is
  still classical and still flagged as such.
- **§IX Closed-Loop Agent** — rewritten as a full discover → decide → act →
  retune cycle (with its own pipeline figure), not just a decision step: a
  four-tier brain fallback chain (LangGraph-orchestrated call → hand-rolled
  Claude → hand-rolled Groq → deterministic rules engine) is now described
  accurately (the LangGraph graph is a single `call_model` node, by design —
  the earlier draft overstated it as multiple named stages), and a new
  "retune" subsection documents the threshold self-tuning step
  (`agent_tuning.py`) that is what actually makes the loop closed rather
  than merely periodic. It still streams its own cycle lifecycle over a
  WebSocket to a live dashboard panel, now with its own dedicated
  `\vidAgentLive` call-out.
- **§X Technology Stack** — its own section and stack diagram explaining
  what each layer is and why it was chosen (previously folded into
  Implementation).
- **§XII Security Analysis and Limitations** now opens with a "drawbacks at
  a glance" table before the detailed itemized discussion, with added rows
  for Local Guard's procedural (not physical) enforcement boundary and the
  precise status of the Layer 5 vs. Layer 6 post-quantum migration.

### 6. Add screenshots (optional)
If you want real UI screenshots (e.g. the AI Requests dashboard, the
Allow/Block email) instead of only the TikZ diagrams, add them in Overleaf:
1. Upload the `.png`/`.jpg` files via Overleaf's file tree.
2. Add `\usepackage{graphicx}` is already included.
3. Drop a figure block where you want it, e.g. in §VI after the gate
   description:
   ```latex
   \begin{figure}[t]
     \centering
     \includegraphics[width=0.9\linewidth]{ai-requests-dashboard.png}
     \caption{The owner-facing AI Requests dashboard.}
   \end{figure}
   ```

### 7. Honest framing — set expectations before you submit
This is a **systems/engineering paper**: it documents a working
implementation with a clear architecture, honest limitations, and no
fabricated benchmark numbers. That makes it a strong fit for:
- a student research symposium or regional IEEE conference,
- a security/privacy or AI-governance **workshop** track,
- an applied-systems submission (e.g. IEEE Access-style venues that accept
  engineering contributions without requiring a novel theoretical result).

It is **not yet** positioned for a top-tier research venue (e.g. IEEE S&P,
USENIX Security, NeurIPS) — those expect an independent red-team evaluation
against your own assembled pipeline (not just citing the underlying open
models' published numbers), a comparison baseline, and usually a user study.
§XIII (Future Work) in the paper lists exactly what that evaluation would need
to look like. If "best recognition" means a top venue, that evaluation is
the next concrete step, not more writing.

## Files
- `main.tex` — the paper
- `references.bib` — BibTeX entries (all real, verifiable publications —
  PhotoGuard, FaceForensics++, CLIP, C2PA, Ed25519, SHA-3, TrustMark,
  CRYSTALS-Dilithium)
