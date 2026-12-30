"""
LikenessGuard API entry point.

Run locally:  uvicorn app.main:app --reload
Control panel:        http://localhost:8000/
Interactive API docs: http://localhost:8000/docs
"""
import json
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from .config import settings
from .database import init_db
from .limiter import limiter
from .routers import admin, agent, ai_gate, auth, cases, consent, decision_page, enroll, gate, home, local_guard, models, originals, protect, scans


def _configure_logging() -> None:
    if settings.is_production:
        class _JsonFormatter(logging.Formatter):
            def format(self, record: logging.LogRecord) -> str:
                return json.dumps({
                    "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
                    "level": record.levelname,
                    "logger": record.name,
                    "message": record.getMessage(),
                    **({"exc": self.formatException(record.exc_info)} if record.exc_info else {}),
                })
        fmt = _JsonFormatter()
        for h in logging.root.handlers:
            h.setFormatter(fmt)
    else:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


_configure_logging()
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Startup checks + table creation + agent loop."""
    if settings.is_production and settings.jwt_secret.startswith("CHANGE-ME"):
        raise RuntimeError("Set a strong JWT_SECRET before running in production")
    if settings.is_production and settings.field_encryption_key.startswith("CHANGE-ME"):
        raise RuntimeError("Set a strong FIELD_ENCRYPTION_KEY before running in production")
    if settings.is_production:
        cors = [o.strip() for o in settings.cors_origins.split(",")]
        if "*" in cors:
            raise RuntimeError("CORS_ORIGINS must not be '*' in production — set an explicit list of allowed origins")
        from .services.signing import public_key  # fails fast if SIGNING_KEY_PATH is missing
        public_key()
    init_db()

    # Inject API keys from settings into environment so agent_brain.py can read them
    import os
    if settings.anthropic_api_key:
        os.environ.setdefault("ANTHROPIC_API_KEY", settings.anthropic_api_key)
    if settings.groq_api_key:
        os.environ.setdefault("GROQ_API_KEY", settings.groq_api_key)

    # Start AI agent background loop
    if settings.agent_enabled:
        from .services.agent import get_agent_loop
        agent_loop = get_agent_loop()
        agent_loop.start()
        log.info("AI agent loop started (interval=%dm)", settings.agent_interval_minutes)

    yield

    # Graceful shutdown
    if settings.agent_enabled:
        from .services.agent import get_agent_loop
        get_agent_loop().stop()


app = FastAPI(
    title=f"{settings.app_name} API",
    version="1.0.0",
    description=(
        "Detects unauthorised AI use of a person's face **and** reposts of their original videos/images "
        "(including AI-edited versions, with the edited regions highlighted), asks the owner to **Allow** or **Block**, "
        "and prepares official YouTube/Instagram complaints. **Protect** content before posting (invisible "
        "watermark + signed ownership certificate + optional anti-AI cloak), and give platforms/AI apps a "
        "**publish gate** that holds any upload containing protected content until the owner approves. Also offers a consent-check API that AI "
        "generator apps call *before* creating content of a real person."
    ),
    lifespan=lifespan,
)

# ── Rate limiting ────────────────────────────────────────────────────────────
app.state.limiter = limiter
app.add_exception_handler(
    RateLimitExceeded,
    lambda req, exc: JSONResponse({"detail": "Rate limit exceeded — slow down and retry."}, status_code=429),
)
app.add_middleware(SlowAPIMiddleware)

# ── CORS ─────────────────────────────────────────────────────────────────────
_cors_origins = [o.strip() for o in settings.cors_origins.split(",")]
if settings.is_production and "*" in _cors_origins:
    log.warning("CORS_ORIGINS='*' in production — override this with explicit origin list")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Security headers ─────────────────────────────────────────────────────────
@app.middleware("http")
async def _security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


for r in (home.router, auth.router, enroll.router, originals.router, protect.router, gate.router, ai_gate.router, scans.router, cases.router, consent.router,
          admin.router, decision_page.router, agent.router, models.router, local_guard.router):
    app.include_router(r)


@app.get("/health", tags=["ops"])
def health() -> dict:
    """Liveness probe — always returns 200 if the process is alive."""
    return {"status": "ok", "app": settings.app_name}


@app.get("/ready", tags=["ops"])
def readiness() -> dict:
    """Readiness probe — checks DB and Qdrant connectivity. Returns 503 if either is down."""
    failures: list[str] = []

    # DB ping
    try:
        from .database import engine
        with engine.connect() as conn:
            conn.execute(__import__("sqlalchemy").text("SELECT 1"))
    except Exception as exc:
        log.error("readiness: DB unreachable: %s", exc)
        failures.append("database")

    # Qdrant ping
    try:
        from .services.vector_store import get_vector_store
        get_vector_store().client.get_collections()
    except Exception as exc:
        log.error("readiness: Qdrant unreachable: %s", exc)
        failures.append("qdrant")

    if failures:
        return JSONResponse({"status": "degraded", "failures": failures}, status_code=503)
    return {"status": "ready", "app": settings.app_name}
