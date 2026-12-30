# LikenessGuard

**Consent-gated content protection for photos and videos.** LikenessGuard lets creators prove they own their work, find unauthorized copies and AI-edited reposts, and make sure nothing is published or generated from their likeness without an explicit **Allow** from the owner.

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](backend/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](backend/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](frontend/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](docker-compose.yml)
[![Paper](https://img.shields.io/badge/paper-IEEE%20format-blue)](paper/)

---

## Demo videos

Short walkthroughs are hosted on Google Drive (linked, not stored in this repository).

| # | Video | Watch |
|---|---|---|
| 1 | Overview: the problem and what LikenessGuard does | [01_overview.mp4](https://drive.google.com/file/d/1GTx1AUT3GN-jfdyOPYWcH7TDE2yK9Ybn/view) |
| 2 | Solution: protect, detect, decide | [02_solution.mp4](https://drive.google.com/file/d/1geJDHNBYWLf7KgKtC5lmAaj6IB0IN2lr/view) |
| 3 | Architecture: services and the PHANTOM protocol | [03_architecture.mp4](https://drive.google.com/file/d/1unKbaE1FqECixJ9Ew6cnosLrM22QR9wh/view) |
| 4 | Agent AI: the autonomous moderation loop | [04_agentai.mp4](https://drive.google.com/file/d/1oQZjLzAxGkj6f1XL1RtTxa7R1Mkx1mej/view) |
| 5 | Protection in action: watermark, certificate, and gate | [05_protection.mp4](https://drive.google.com/file/d/16rqmahEXLyIGOK4Wdg7W2J6kpBBmVdWx/view) |
| 6 | Full UI walkthrough | [ui_walkthrough.mp4](https://drive.google.com/file/d/150wf1nBhxBJ2EL2U-k8Zjfn98rEzV3XG/view) |

---

## Table of contents

1. [Why this exists](#why-this-exists)
2. [Key features](#key-features)
3. [Architecture](#architecture)
4. [How it works, step by step](#how-it-works-step-by-step)
5. [The PHANTOM protocol](#the-phantom-protocol)
6. [Security and encryption](#security-and-encryption)
7. [Tech stack](#tech-stack)
8. [Database](#database)
9. [Repository layout](#repository-layout)
10. [Getting started with Docker](#getting-started-with-docker)
11. [Running without Docker](#running-without-docker)
12. [Configuration](#configuration)
13. [API overview](#api-overview)
14. [Testing](#testing)
15. [Evaluation](#evaluation)
16. [Limitations](#limitations)
17. [Roadmap](#roadmap)
18. [Paper and citation](#paper-and-citation)

---

## Why this exists

Copyright gives creators a right, but enforcing it is slow and reactive: a copy is found after it has spread, and proof of authorship is weak. Generative AI makes this worse. A face can be swapped in seconds, and an original can be edited and reposted before the creator sees it.

LikenessGuard works in three places:

- **Before publishing**, the owner registers content and gets an invisible watermark and a signed ownership certificate.
- **During publishing**, a platform or AI app calls the publish gate. Protected content is held until the owner decides.
- **After publishing**, scans find copies and AI-edited reposts. Each match goes to the owner as a case with evidence, and the owner chooses **Allow** or **Block**.

---

## Key features

- **Invisible, resize-proof watermarks** for images and video, recoverable after JPEG re-encoding and platform resizing.
- **Signed ownership certificates** (Ed25519 plus post-quantum ML-DSA-65) that anyone can verify offline.
- **Scan pipeline** that finds likeness matches (face embeddings) and content re-use (perceptual hashes with geometric verification).
- **Edited-region highlighting**: owners see the original next to the repost, with changed areas marked.
- **Publish gate and consent API** so platforms and AI generators must ask before publishing or generating.
- **Owner decisions by email or app**: Allow or Block with no login required, plus an evidence PDF for each case.
- **Agent AI**: a closed-loop moderation agent that triages cases and adjusts its own thresholds, with every action visible in a live feed.
- **Local Guard**: a consent gate for an owner's stored data. No automated caller, including an AI agent, can decrypt a guarded field without a live human approval.
- **Field-level encryption** for personal data, using two layered ciphers.

---

## Architecture

```mermaid
flowchart LR
    subgraph Client
        UI[React + TypeScript<br/>Vite, served by nginx]
    end

    subgraph Core
        API[FastAPI API<br/>routers, auth, gate, consent]
        W[Celery worker<br/>ML and scan jobs]
        B[Celery beat<br/>scheduled jobs, agent loop]
    end

    subgraph Data
        PG[(PostgreSQL 16<br/>users, cases, audit log)]
        R[(Redis 7<br/>task queue)]
        Q[(Qdrant<br/>face and frame vectors)]
        S[(Storage volume<br/>media, certificates, reports)]
    end

    subgraph External
        AI[AI apps and platforms<br/>X-API-Key]
        M[Email and push]
    end

    UI -->|/api| API
    AI -->|publish gate, consent check| API
    API --> PG
    API --> Q
    API --> S
    API -->|enqueue| R
    R --> W
    B -->|enqueue| R
    W --> PG
    W --> Q
    W --> S
    API --> M
```

**Services** (defined in [`docker-compose.yml`](docker-compose.yml)):

| Service | Role |
|---|---|
| `web` | React UI, built and served by nginx. Proxies `/api` to the API so the browser talks to one origin. |
| `api` | FastAPI application: auth, uploads, protect and verify endpoints, publish gate, consent API, decision pages. |
| `worker` | Celery worker for heavy work: face detection, fingerprinting, watermark embedding, scans. |
| `beat` | Celery beat for scheduled jobs, including the Agent AI loop. |
| `postgres` | Primary database (users, originals metadata, scans, cases, usage requests, audit log). |
| `redis` | Celery broker and result backend. |
| `qdrant` | Vector index for face embeddings and perceptual-hash fingerprints. |

---

## How it works, step by step

### 1. Register your content (protect)

1. The owner uploads a photo or video through **Protect & Post**, or calls `POST /api/v1/protect`.
2. The protect pipeline runs in order: optional anti-AI cloak, then watermark embedding, then registration, then certificate signing.
3. The owner downloads the **protected copy** and posts that file. The original is not needed again for verification.
4. The certificate records the content hashes, the watermark ID, the perceptual fingerprints, and the signatures. It can be checked at `POST /api/v1/verify`.

### 2. Gate publishing (publish gate)

1. A platform or AI app calls `POST /api/v1/gate/check` before publishing an upload.
2. LikenessGuard decodes the watermark and matches fingerprints.
3. If nothing matches, the result is `not_protected` and the upload can go live.
4. If it matches a protected original, the result is `hold`. The owner gets an email or push notification with **Allow** and **Block**.
5. The caller is notified of the decision through a signed callback. If the owner does not answer within 72 hours, the request expires and counts as denied.

### 3. Detect copies and reposts (scan)

1. The owner or a reviewer uploads a file or URL to scan (`/api/v1/scans/upload`, `/url`, or `/youtube`).
2. **Likeness pass:** faces are detected and embedded with InsightFace (ArcFace), then searched in Qdrant against enrolled owners.
3. **Content re-use pass:** keyframes are hashed with perceptual hashes. Candidates are verified with ORB keypoints and RANSAC, aligned, and differenced to find edited regions.
4. For video, audio fingerprinting and CLIP similarity help break ties.
5. Each match becomes a **case** with a confidence score and evidence frames.

### 4. Decide on the case

1. Cases with high confidence are routed to the Agent AI for automatic triage. Low-confidence cases are dismissed. Everything in between goes to the owner.
2. The owner sees the **original and the repost side by side**, with changed regions highlighted, and chooses **Allow** or **Block**.
3. On **Block**, LikenessGuard creates an evidence PDF and a ready-to-file complaint for the platform. The owner files it. LikenessGuard does not submit forms automatically.

### 5. Watch the agent work (Agent AI)

The agent runs as a LangGraph state machine on a schedule and on demand:

1. **Observe**: read open cases and their confidence.
2. **Decide**: ask the decision brain. It tries, in order, Anthropic Claude, then Groq-hosted open models, then a deterministic rules engine, so a provider outage never stops triage.
3. **Act**: auto-review, auto-dismiss, or escalate to the owner, and write each action to the audit log.
4. **Tune**: thresholds (`auto_review_threshold`, `auto_dismiss_threshold`) are adjusted from recent outcomes through `agent_tuning.py`, which closes the loop.

Every action is streamed to the **live run feed** in the UI over WebSocket, so a human can watch each automatic decision as it happens.

### 6. Protect stored data (Local Guard)

Local Guard applies the same "ask before you act" rule to an owner's stored data:

1. A guarded field can only be decrypted through `ConsentGate`, which creates an `ApprovalRequest`.
2. A **human** caller receives the request immediately and approves or denies it.
3. An **automated** caller (for example, an AI agent) polls `wait_for_decision()` and waits for a human decision. It cannot approve its own request.
4. Approvals are enforced in one software choke point, and each decision is audited.

---

## The PHANTOM protocol

PHANTOM is the seven-layer provenance protocol that produces each ownership certificate. Each layer adds a proof that the next layer depends on.

```mermaid
flowchart TB
    L1["L1 · Content DNA v2<br/>SHA3-256 + BLAKE2b + SHA3-512, XOR-fused"] --> L2
    L2["L2 · Perceptual hash<br/>pHash, dHash, aHash; Hamming-distance matching"] --> L3
    L3["L3 · Temporal Merkle Seal<br/>per-frame SHA3-256 Merkle tree"] --> L4
    L4["L4 · MerkleChain v2<br/>6 leaves plus temporal root"] --> L5
    L5["L5 · Zero-knowledge ownership proof<br/>Schnorr over RFC 3526 MODP-2048"] --> L6
    L6["L6 · Hybrid signature<br/>Ed25519 + ML-DSA-65 (FIPS 204), both must verify"] --> L7
    L7["L7 · Anchor<br/>local SHA3-256 timestamp; optional OpenTimestamps"]
```

| Layer | What it proves | Notes |
|---|---|---|
| L1 Content DNA v2 | The exact bytes of the protected file | Three hashes fused, so breaking one is not enough |
| L2 Perceptual hash | The content still looks the same after re-encoding or resizing | Matched by Hamming distance |
| L3 Temporal Merkle Seal | Each frame and its position in time | Lets a clip be checked frame by frame |
| L4 MerkleChain v2 | The layers above, bound together | Extended with a temporal root |
| L5 ZK ownership proof | The owner knows the secret behind the registration, without revealing it | Schnorr proof. It is **not** post-quantum. |
| L6 Hybrid signature | Who registered it, and when | Ed25519 and ML-DSA-65 over the same manifest; verification requires both |
| L7 Anchor | The certificate existed at a given time | Local timestamp; an optional OpenTimestamps anchor. An Ethereum anchor is a stub. |

---

## Security and encryption

**In transit:** HTTPS is expected at the edge (Caddy, nginx, or your cloud load balancer). See the production checklist in [docs/GUIDE.md](docs/GUIDE.md).

**At rest, field level:** personal fields use `EncryptedString` and `EncryptedText` column types. Each value is encrypted with **AES-256-GCM** and then **ChaCha20-Poly1305**. Two sub-keys are derived with Scrypt. The stored format is `salt + nonce1 + nonce2 + ciphertext`.

**Searchability trade-off:** encrypted columns cannot be used in `WHERE` or `LIKE` clauses. Lookups use separate, deliberately indexed fields.

**Signatures:** certificates are signed with Ed25519 and ML-DSA-65. Public keys are published at `/.well-known/likenessguard-signing-key.pem`. Private keys are never committed; they are generated on first run into a secrets volume.

**Access control:** role-based users (owner, reviewer, admin), API keys for platforms and AI apps, signed one-time decision links, a legal audit trail, and rate limiting.

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, Recharts |
| API | FastAPI, Pydantic, SQLAlchemy 2.0, Alembic, psycopg 3 |
| Background jobs | Celery 5, Redis, Celery beat |
| Database | PostgreSQL 16 (SQLite for local development) |
| Vector search | Qdrant |
| Face recognition | InsightFace (ArcFace) on ONNX Runtime |
| Image and video | OpenCV, NumPy, FFmpeg |
| Agent | LangGraph, Anthropic Claude, Groq-hosted open models, deterministic rules fallback |
| Cryptography | `cryptography` (AES-GCM, ChaCha20-Poly1305, Ed25519, Scrypt), `pqcrypto` (ML-DSA-65) |
| Containers | Docker, Docker Compose |

---

## Database

| Table | Purpose |
|---|---|
| `users` | Accounts, roles, identity-verification status |
| `face_templates` | Enrolled face embeddings (references Qdrant points) |
| `original_content` | Registered originals: hashes, fingerprints, certificate data |
| `scan_jobs` | Scan requests and their status |
| `cases` | Matches found by scans, with confidence, evidence, and decision state |
| `usage_requests` | Publish-gate holds waiting for an owner decision |
| `ai_use_requests` | Consent requests from AI apps |
| `api_clients` | API keys for platforms and AI apps |
| `consent_requests` | Permission requests and their outcomes |
| `audit_log` | Legal audit trail of actions |
| `agent_runs`, `agent_tasks` | Agent AI runs and each action they took |
| `agent_config` | Agent thresholds and settings |

Schema changes go through Alembic migrations (`alembic revision --autogenerate`, then `alembic upgrade head`).

---

## Repository layout

```
likenessguard/
├── backend/
│   ├── app/
│   │   ├── main.py           FastAPI app, routers, startup checks
│   │   ├── config.py         settings loaded from environment variables
│   │   ├── models.py         database tables and case lifecycle
│   │   ├── routers/          HTTP endpoints (auth, protect, gate, scans, cases, consent, agent, local guard, admin)
│   │   ├── services/         watermarking, signing, PHANTOM, fingerprints, face engine, agent, encryption
│   │   │   ├── agent/        LangGraph agent and decision brains
│   │   │   ├── encryption/   field-level cipher helpers
│   │   │   └── phantom/      seven-layer provenance protocol
│   │   ├── workers/          Celery app and tasks
│   │   └── templates/        Allow/Block pages for email links
│   ├── migrations/           Alembic migrations
│   ├── tests/                pytest suite
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/                  React application
│   ├── nginx.conf            serves the app and proxies /api
│   └── Dockerfile
├── paper/                    IEEE-format paper (LaTeX source, references, scripts)
├── docker-compose.yml        full stack definition
├── .env.example              every environment variable, with placeholder values
└── docs/GUIDE.md             the original, detailed operations guide
```

---

## Getting started with Docker

**Requirements:** Docker Desktop (Windows, macOS, or Linux) with Compose v2.

**1. Clone the repository**

```powershell
git clone https://github.com/Sunkeerth/likenessguard-phantom.git
cd likenessguard-phantom
```

**2. Create your environment file and set real secrets**

```powershell
Copy-Item .env.example .env
```

Open `.env` and replace every `replace-…` placeholder. At minimum, set `JWT_SECRET`, `FIELD_ENCRYPTION_KEY`, and `POSTGRES_PASSWORD`. Never commit `.env`.

**3. Build and start the stack**

```powershell
docker compose up --build -d
```

**4. Create an admin user**

```powershell
docker compose exec api python -m app.cli create-user --email you@example.com --name "Your Name" --role admin
```

**5. Open the app**

- App: http://localhost:8080
- API documentation (Swagger): http://localhost:8000/docs
- Qdrant dashboard: http://localhost:6343/dashboard

**Useful commands**

```powershell
docker compose logs -f api          # follow one service's logs
docker compose up --build api worker web   # rebuild only the changed services
docker compose exec api alembic upgrade head   # apply database migrations
docker compose down                 # stop the stack (add -v to erase all data)
```

The first scan downloads the InsightFace `buffalo_l` models (about 300 MB) into a shared volume, so later containers do not download them again.

---

## Running without Docker

For development on a single machine, SQLite and an in-memory Qdrant are used by default.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# optional anti-AI cloak: pip install -r requirements-cloak.txt, then set CLOAK_ENABLED=true
uvicorn app.main:app --reload
python -m app.cli create-user --email you@example.com --name "Your Name" --role admin
```

Then open http://localhost:8000/docs.

To run the frontend on its own:

```powershell
cd frontend
npm install
npm run dev
```

---

## Configuration

All settings are environment variables, documented with placeholder values in [`.env.example`](.env.example). The main groups:

| Group | Variables |
|---|---|
| Core | `ENVIRONMENT`, `PUBLIC_BASE_URL`, `CORS_ORIGINS`, `WEB_PORT` |
| Security | `JWT_SECRET`, `FIELD_ENCRYPTION_KEY`, `SIGNING_KEY_PATH`, `PQ_SIGNING_KEY_PATH` |
| Database | `POSTGRES_PASSWORD` (Docker), `DATABASE_URL` |
| Face and matching | `FACE_ENGINE`, `USE_GPU`, `FACE_MATCH_THRESHOLD`, `FRAMES_PER_VIDEO`, `DEEPFAKE_THRESHOLD` |
| Watermark and cloak | `WATERMARK_SCALES`, `CLOAK_ENABLED` |
| Usage and consent | `USAGE_REQUEST_HOURS` |
| Agent AI | `AGENT_ENABLED`, `AGENT_INTERVAL_MINUTES`. Optional: `ANTHROPIC_API_KEY` and `GROQ_API_KEY`. Without them the agent uses the rules engine. |
| Email | `MAIL_FROM`. Optional: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`. Without SMTP, owner notifications are not emailed. |

Optional variables are listed commented out in `.env.example`. Uncomment and set them to enable the feature.

Never commit real values. Keep `.env` local, and use a secrets manager in production.

---

## API overview

The interactive reference is at `/docs` once the API is running. The main endpoints:

| Area | Examples |
|---|---|
| Auth | `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me` |
| Protect and verify | `POST /api/v1/protect`, `GET /api/v1/protect/{id}/certificate`, `POST /api/v1/verify` |
| Publish gate | `POST /api/v1/gate/check`, `GET /api/v1/gate/status/{id}` |
| Originals | `POST /api/v1/originals`, `GET /api/v1/originals` |
| Scans | `POST /api/v1/scans/upload`, `POST /api/v1/scans/url`, `POST /api/v1/scans/youtube` |
| Cases | `GET /api/v1/cases`, `GET /api/v1/cases/{id}`, `POST /api/v1/cases/{id}/decision`, `GET /api/v1/cases/{id}/report.pdf` |
| Consent API (AI apps) | `POST /api/v1/consent/check`, `GET /api/v1/consent/status/{id}` |
| Agent | run status, the live WebSocket feed, and manual run triggers |
| Admin | `POST /api/v1/admin/api-clients`, `POST /api/v1/admin/users/{id}/role` |

The full table of endpoints, with who may call each, is in [docs/GUIDE.md](docs/GUIDE.md).

---

## Testing

```powershell
cd backend
pip install pytest
pytest -q
```

The suite covers the likeness flow, the consent API, and content re-use: AI-edited image and video reposts, plain and mirrored re-uploads, unrelated content, shared-logo false matches, and ownership-claim conflicts.

---

## Evaluation

The paper reports a robustness evaluation on a small battery of protected-derivative cases:

- **14 of 14** protected derivatives detected by the live `/verify` endpoint (100% recall on this battery)
- **0 of 3** unrelated videos flagged (no false positives on this battery)

This is a small-scale evaluation. The paper discusses its limits and what a larger study would need. Full details are in [`paper/`](paper/).

---

## Limitations

LikenessGuard is a research prototype. Please read these before relying on it.

- **Reporting is assisted, not automatic.** YouTube and Instagram do not offer public APIs for privacy or impersonation complaints. LikenessGuard prepares the complaint and evidence, and the owner files it.
- **Platform scanning is limited to legal sources:** uploads, direct media URLs, and YouTube thumbnails through the official API.
- **The publish gate only helps where it is integrated.** Platforms and AI apps must call it. Protected content can still be copied and re-uploaded elsewhere.
- **Heavy crops, picture-in-picture, and split-screen reactions** can evade the perceptual-hash recall step.
- **Audio re-use is not fully covered** yet.
- **No deepfake model ships with this repository.** Train or obtain one and export it to ONNX as described in `services/deepfake.py`.
- **The Schnorr proof (L5) is not post-quantum.** The signatures in L6 are.
- **The Ethereum anchor (L7) is a stub.**
- **Local Guard's guarantee is a software guarantee**, enforced at one choke point. It is not a hardware-isolation guarantee.

For the full list of checks before going live, see [docs/GUIDE.md](docs/GUIDE.md).

---

## Roadmap

1. Mobile app for enrollment with a liveness check, push alerts, and Allow/Block decisions
2. Reviewer dashboard on top of the pending-review case queue
3. Scheduled YouTube monitoring per enrolled owner
4. Audio fingerprinting for video re-use
5. A second copy-detection embedding (for example SSCD) to strengthen recall
6. C2PA signing of owners' original content

---

## Paper and citation

The accompanying paper, *LikenessGuard: A Consent-Gated, Multi-Layer Cryptographic Framework for Preventing Unauthorized AI Use of Personal Likeness and Original Content*, is in [`paper/`](paper/). The LaTeX source is in `paper/main.tex`, and the bibliography is in `paper/references.bib`.

Please cite the paper if you build on this work. A preprint link will be added here when it is published.

---

## License

No license has been chosen yet. Until one is added, all rights are reserved by the author. Please ask before reusing the code.

---

*Built by Sunkeerth Yalpi.*
