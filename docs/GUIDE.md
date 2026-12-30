# LikenessGuard

Protects people from two kinds of misuse and sends every finding to the **original owner**
to **Allow** or **Block**:

1. **Likeness** — their *face* appears in someone else's content (deepfake, face swap).
2. **Content re-use** — their *original video or photo* is re-posted, often with AI edits
   added (new objects, swapped faces, changed background). The system shows the owner
   **original vs. repost with the edited regions highlighted**.

On Block it prepares an evidence PDF and a ready-to-file complaint for **YouTube** or
**Instagram** (privacy route for likeness, copyright route for re-used content). It also
gives AI generator apps a **consent API** so permission is asked *before* content is created.

```
 Owner enrolls selfies ──► face embeddings (Qdrant)
                                   ▲
 Content submitted ──► frames ──► face detect + ArcFace ──► match? ──► deepfake score
 (upload / URL / YouTube)                                       │
                                                                 ▼
                                               Case: pending_review
                                                                 │  reviewer confirms
                                                                 ▼
                                   Owner gets email/push ──► Allow / Block form
                                          │                        │
                                       allowed                 report_ready
                                                     (evidence PDF + complaint text
                                                      + official form link)
                                                                 │ owner files it
                                                                 ▼
                                                 submitted ──► removed / rejected

 Owner registers originals ──► pHash fingerprints (Qdrant) + keyframes
                                   ▲
 Same scanned frames ──► pHash candidates ──► ORB geometric verification ──► align + diff
                                                                 │      (edited regions, % changed)
                                                                 ▼
                                    Case(content_reuse) → same review → Allow / Block flow

 AI app ──► POST /consent/check (photo) ──► enrolled? ──► owner approves / denies
```

## Protect before posting + publish gate (consent before re-upload)

```
 Owner: POST /protect ──► invisible watermark (mark id) + signed ownership certificate
                          (+ optional anti-AI cloak for photos) ──► download, post THAT copy

 Someone AI-edits it and uploads it
        │
 Platform / AI app: POST /gate/check (before publishing)
        │  watermark decode + fingerprint match
        ├── not found ─────────────► not_protected  → publish
        └── protected original ────► hold  → owner gets email/push "Allow / Block"
                                              ├── Allow  → approved → publish   (callback sent)
                                              ├── Block  → denied   → reject    (callback sent)
                                              └── 72 h no answer → expired = denied
```

| Layer | What it gives | Survives | Doesn't survive |
|---|---|---|---|
| Invisible watermark (`watermark.py`) | Owner id inside the pixels, even with metadata stripped | JPEG, platform resize (1080/720 px), AI edits to part of the frame, re-encoded video | Crops, very small resizes (≤480 px), re-generation by an AI model |
| Fingerprint (`fingerprint.py` + `tamper.py`) | Recognises the content itself, measures edits | Crops, mirrors, colour changes, AI edits | Heavy crops, picture-in-picture |
| Signed certificate (`signing.py`) | Ed25519-signed proof of who registered what, when, with which terms; anyone verifies at `/api/v1/verify` | Forgery (any change breaks the signature) | — (it's a record, not embedded in the file) |
| Anti-AI cloak (`cloak.py`, optional) | Makes Stable-Diffusion-family editors produce distorted results | Light use | Strong compression/resizing, other AI models (GPT-image, Gemini, Midjourney may be unaffected), videos |

**What this can and can't do.** No encryption can stop a public photo or video from being
AI-edited. If it can be seen, it can be screen-recorded. What this system enforces is
consent at publish time: **wherever the gate is integrated** (a platform's upload pipeline,
an AI app's export button), protected content can't go live without the owner's Allow. Getting
Instagram, YouTube and AI tool makers to call `/gate/check` is the business-development step.
Until then, the scan → report flow covers the platforms that don't integrate.

Tested: watermark recovered after Instagram-style resize + JPEG and after 720 px + JPEG q70
(3 sizes); ≤1 false decode in 40 unmarked images (CRC + database check); AI-edited copies held
by watermark, cropped AI edits held by fingerprint; a video still identified after re-encoding
at 720 px CRF 28; the cloak's optimisation verified with a stand-in encoder. The real SD-VAE
cloak was **not** run here (no model download possible). Test it on a GPU before enabling it.

## How AI-edit detection on original content works

| Step | What happens | Why |
|---|---|---|
| Register | Owner uploads the master file. SHA-256 + timestamp stored; 2 keyframes/sec fingerprinted with a 64-bit perceptual hash; small keyframes kept; upload deleted | Proof of ownership/priority; compact searchable index |
| Anti-abuse | Same file or mostly same frames already registered by someone else → 409 | Stops people claiming others' work |
| Recall | Each scanned frame's pHash (and its mirror) searched in Qdrant within 20 bits | Survives re-encode, resize, filters, flips |
| Precision | ORB keypoints + RANSAC: ≥25 consistent matches, aligned copy covers ≥50% of the frame, and ≥60% of *textured* pixels agree after alignment | Survives crops and edits; rejects unrelated videos sharing only a logo/caption/layout |
| Align | Repost warped onto the original keyframe (homography), colours normalised | Undo crop/zoom/colour grading before comparing |
| Diff | Blurred difference → threshold → morphology → regions; compared with neighbouring keyframes too | Finds *where* it was changed; ignores codec noise and normal motion |
| Classify | ≥2% of frame changed → **modified copy**, else **plain re-upload** | Owner sees which it is |

Tested on synthetic data: 28/30 cropped AI-edited reposts and 30/30 plain reposts verified;
0/300 unrelated pairs and 0/30 shared-logo pairs falsely matched. Tune thresholds in `config.py` on real data before launch.

Limits: heavy crops (>~25%), picture-in-picture, or split-screen reactions can evade pHash
recall — add a deep copy-detection embedding (e.g. SSCD) as a second vector. Audio re-use is
not covered yet (add audio fingerprinting such as Chromaprint).

## Easiest: one-shot setup (Windows or Ubuntu)

```bash
python setup_socialai.py        # Windows: py setup_socialai.py
```
Stay for the first 1-2 minutes (it may ask for admin/sudo once). When it prints
**YOU CAN LEAVE NOW**, it creates the `SocialAI` virtual environment, installs everything,
downloads the AI models, creates keys and config, builds Docker images and runs the tests.
Then read `SETUP_REPORT.txt`, run `create_admin` and `run_api`, and open http://localhost:8000/docs.
Options: `--no-cloak`, `--no-docker`, `--no-models`, `--no-tests`, `--cpu`, `--force`.

## Quick start (manual, no Docker)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# optional anti-AI cloak: pip install -r requirements-cloak.txt  (and CLOAK_ENABLED=true)
uvicorn app.main:app --reload            # SQLite + in-memory Qdrant by default
python -m app.cli create-user --email you@example.com --name "Your Name" --role admin
```
Open **http://localhost:8000/docs** for interactive API docs. The first scan downloads the
InsightFace `buffalo_l` models (~300 MB).

## Production (Docker)

```bash
cp .env.example .env      # set JWT_SECRET, POSTGRES_PASSWORD, PUBLIC_BASE_URL, SMTP…
docker compose up --build -d
docker compose exec api python -m app.cli create-user --email you@x.com --name "You" --role admin
```
Open **http://localhost:8080** for the app (http://localhost:8000/docs for the raw API).

Services: `web` (React UI, built and served by nginx — also reverse-proxies `/api` to
`api` so the browser only talks to one origin), `api` (FastAPI), `worker` (Celery ML
jobs), `beat` (scheduled jobs), `postgres`, `redis`, `qdrant`. Volumes: `pgdata` (database),
`qdrant` (vector index), `storage` (uploads/evidence/reports), `insightface` (downloaded
face models, shared by `api`/`worker` so they aren't re-downloaded per container).
For a public deployment, put HTTPS termination (Caddy, an external nginx, or your cloud
load balancer) in front of `web`.

**Updating:** after changing backend or frontend code, `docker compose up --build api worker web`
rebuilds just those images (postgres/redis/qdrant are unmodified base images and don't need
rebuilding). After a model change, generate a migration (`docker compose exec api alembic
revision --autogenerate -m "..."`) and apply it (`docker compose exec api alembic upgrade head`).
To add a feature that needs a new setting, add it to `backend/app/config.py` and
`.env.example`, then reference it under the relevant service's `environment:` in
`docker-compose.yml` — everything else stays the same. `docker compose logs -f <service>`
tails a single service's logs; `docker compose down` stops the stack (add `-v` to also
wipe volumes, i.e. start the database and vector index from scratch).

## Tests

```bash
cd backend && pip install pytest && pytest -q
```
Covers the likeness flow, the consent API, and content re-use: AI-edited image and video
reposts, plain and mirrored re-uploads, unrelated content, shared-logo false matches,
ownership-claim conflicts.

## API reference

| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | `/api/v1/auth/register` | anyone | Create owner account |
| POST | `/api/v1/auth/login` | anyone | Get JWT (form: username=email, password) |
| GET | `/api/v1/auth/me` | user | Profile |
| PUT | `/api/v1/auth/me/push-token` | user | Register mobile push token |
| DELETE | `/api/v1/auth/me` | user | Erase account + face data |
| POST | `/api/v1/enroll` | owner | Upload 1–10 selfies |
| POST | `/api/v1/protect` | owner | Protect a photo/video before posting → watermarked copy + signed certificate |
| GET | `/api/v1/protect/{id}/download` | owner | Download the protected file to post |
| GET | `/api/v1/protect/{id}/certificate` | owner | Signed ownership certificate |
| POST | `/api/v1/verify` | public | Is this file protected? Shows the certificate + signature check |
| GET | `/.well-known/likenessguard-signing-key.pem` | public | Public key to verify certificates offline |
| POST | `/api/v1/gate/check` | platform/AI app (X-API-Key) | Before publishing: not_protected / hold / approved / denied |
| GET | `/api/v1/gate/status/{id}` | platform/AI app | Poll a held upload |
| GET | `/api/v1/usage-requests` | owner | Who wants to post my content |
| GET | `/api/v1/usage-requests/{id}/comparison` | owner | Original vs. their version (edits in red) |
| POST | `/api/v1/usage-requests/{id}/decision` | owner | Allow / Block |
| GET/POST | `/usage/{token}` | owner (email link) | Allow/Block page, no login |
| POST | `/api/v1/originals` | owner | Register an original video/image (+ title, original post URL) |
| GET | `/api/v1/originals` | owner | List registered originals |
| DELETE | `/api/v1/originals/{id}` | owner | Unregister an original |
| POST | `/api/v1/scans/upload` | user | Scan a video/image file |
| POST | `/api/v1/scans/url` | user | Scan a direct media URL |
| POST | `/api/v1/scans/youtube` | user | Scan a YouTube video (thumbnail, official API) |
| GET | `/api/v1/scans/{id}` | user | Job status |
| GET | `/api/v1/cases` | user/staff | List cases (`?status=pending_review` for staff) |
| GET | `/api/v1/cases/{id}` | user/staff | Case detail |
| GET | `/api/v1/cases/{id}/evidence` | user/staff | Evidence frame |
| POST | `/api/v1/cases/{id}/review` | staff | Confirm / dismiss detection |
| POST | `/api/v1/cases/{id}/decision` | owner | Allow / Block (mobile app) |
| GET | `/api/v1/cases/{id}/report.pdf` | owner/staff | Evidence PDF |
| GET | `/api/v1/cases/{id}/submission-pack` | owner/staff | Form link + steps + complaint text |
| POST | `/api/v1/cases/{id}/platform-status` | owner/staff | submitted / removed / rejected |
| GET/POST | `/decision/{token}` | owner (email link) | Allow/Block web form, no login |
| POST | `/api/v1/consent/check` | AI app (X-API-Key) | May I generate from this face? |
| GET | `/api/v1/consent/status/{id}` | AI app | Poll pending request |
| GET | `/api/v1/consent/requests` | owner | Incoming permission requests |
| POST | `/api/v1/consent/requests/{id}/decision` | owner | Approve / deny |
| POST | `/api/v1/admin/api-clients` | admin | Issue API key to an AI app |
| POST | `/api/v1/admin/users/{id}/role` | admin | Set role |
| POST | `/api/v1/admin/users/{id}/verify-identity` | admin | Mark KYC passed |

## Project layout

```
backend/app/
  main.py              FastAPI app, routers, startup checks
  config.py            all settings (env vars)
  models.py            DB tables + case lifecycle
  schemas.py           API request/response contracts
  security.py          bcrypt, JWT, signed decision links, API keys
  audit.py             legal audit trail
  routers/             HTTP endpoints (auth, enroll, originals, protect, gate, scans, cases, consent, admin, decision page)
  services/
    face_engine.py     InsightFace detection + ArcFace embeddings
    vector_store.py    Qdrant search
    deepfake.py        pluggable ONNX deepfake classifier
    media.py           safe downloads (SSRF-guarded), frame sampling
    youtube.py         YouTube Data API
    watermark.py       invisible, resize-proof ownership watermark (images + video)
    signing.py         Ed25519-signed ownership certificates
    cloak.py           optional anti-AI-edit cloak for photos (PhotoGuard-style)
    protect.py         protect pipeline: cloak → watermark → register → certificate
    usage_flow.py      publish gate, owner Allow/Block, signed platform callbacks
    fingerprint.py     perceptual-hash fingerprints of original content (Qdrant)
    tamper.py          geometric verification, alignment, edited-region localisation
    pipeline.py        enrollment, original registration, scan → case logic (both passes)
    case_flow.py       case state machine
    notifier.py        email + push
    platforms.py       YouTube / Instagram playbooks (privacy + copyright routes)
    report_generator.py evidence PDF
  workers/             Celery app + tasks
  templates/decision.html  Allow/Block form for detected misuse
  templates/usage.html     Allow/Block form for publish-gate requests
```

## Important — what this does and does not do

**Reporting is assisted, not automatic.** YouTube and Instagram have no public API for filing
privacy/impersonation complaints, and both require the affected person to file. LikenessGuard
prepares everything (official form link, steps, complaint text, evidence PDF) so the owner
files in a couple of minutes. Do not automate form submission with bots — it violates their
terms and gets accounts banned. When you are accepted into a partner programme (e.g. YouTube
Priority Flagger), add an automated submitter in `services/platforms.py`.

**Platform scanning is limited to legal sources.** Uploads, direct media URLs, and YouTube
thumbnails via the official API. Full-video access to YouTube/Instagram content requires a
partnership — until then, users upload screen recordings of suspicious posts.

**No deepfake model ships with this repo.** Train or obtain one (FaceForensics++, DFDC,
Celeb-DF) and export to ONNX per the contract in `services/deepfake.py`. Without it, human
reviewers decide whether content is synthetic. Retrain regularly; detectors go stale.

## Before going live — checklist

- [ ] Strong `JWT_SECRET`, HTTPS, restricted `CORS_ORIGINS`
- [ ] `SIGNING_KEY_PATH` → Ed25519 key in a secrets manager (`openssl genpkey -algorithm ed25519 -out key.pem`)
- [ ] Re-tune watermark strength (`WATERMARK_SCALES`) and verification thresholds on real photos/videos
- [ ] Real KYC (e.g. DigiLocker) → call `verify-identity`; only verified users should file reports
- [ ] Alembic migrations instead of `create_all`
- [ ] Encrypted disks/backups for Postgres, Qdrant and `storage/` (biometric data)
- [ ] Privacy policy + consent screens compliant with India's DPDP Act
- [ ] Rate limiting (e.g. at the proxy) on `/auth`, `/scans`, `/consent/check`
- [ ] Monitoring (Sentry, Prometheus) and log retention policy
- [ ] Legal review of the declaration and complaint text
- [ ] Re-verify platform form URLs in `services/platforms.py`

## Next pieces to build

1. Flutter mobile app (enroll with liveness check, push alerts, Allow/Block, case tracker)
2. Reviewer dashboard (React) on top of `/cases?status=pending_review`
3. Voice cloning detection (ECAPA-TDNN embeddings + anti-spoofing model)
4. Scheduled YouTube monitoring per enrolled user (`youtube.search_videos`)
5. C2PA signing of owners' original content
