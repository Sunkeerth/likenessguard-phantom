# LikenessGuard API / worker image
FROM python:3.12-slim
# it an smaller weight of python:3.12-slim-bullseye, but it is not supported by many packages (e.g. insightface)

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# Sets environment variables inside the future container. PYTHONUNBUFFERED=1 makes Python print logs
# immediately instead of buffering them (so docker logs shows output live, not in delayed chunks).

# build-essential: insightface compiles a small Cython extension
# libglib2.0-0 / libgl1: OpenCV runtime deps; ffmpeg: watermarking videos (keeps audio)
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential libglib2.0-0 libgl1 curl ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# apt-get update: refreshes the local index of available software packages from Debian's
# repositories so the container knows where to fetch the latest versions.
# && chains the commands. apt-get install -y installs the listed packages, automatically
# answering "yes" to any confirmation prompts.
# --no-install-recommends prevents apt from installing optional "nice-to-have" packages,
# significantly reducing the final image size.

WORKDIR /app
COPY requirements.txt .
# requirements.txt has no index pin for torch, so plain PyPI resolution grabs
# the CUDA build (~800MB torch wheel + ~2GB of nvidia-*-cu12 dependencies this
# CPU-only deployment (USE_GPU=false) never uses) — the actual reason repeated
# builds here kept dying mid-download on a slower connection. Install the real
# CPU-only wheels from PyTorch's own index first; `pip install -r` below then
# finds torch/torchvision already satisfied and leaves them alone.
# --mount=type=cache: this connection has been flaky enough during development
# that pip installs keep needing retries — a BuildKit cache mount keeps already-
# downloaded wheels across attempts (it's build cache, not an image layer, so it
# never bloats the final image) instead of re-downloading everything from zero
# every time one package's download gets corrupted or times out.
RUN --mount=type=cache,target=/root/.cache/pip \
    PIP_NO_CACHE_DIR=0 pip install --timeout 180 --retries 8 \
        torch==2.4.1+cpu torchvision==0.19.1+cpu \
        --index-url https://download.pytorch.org/whl/cpu
RUN --mount=type=cache,target=/root/.cache/pip \
    PIP_NO_CACHE_DIR=0 pip install --timeout 180 --retries 8 -r requirements.txt
# Optional anti-AI cloak (large image): docker build --build-arg WITH_CLOAK=1 .
# Docker caches each step. If you only change your Python code later (not requirements.txt),
# Docker reuses the cached "pip install" layer instead of re-downloading 2GB of
# torch/onnxruntime every single rebuild. That's why dependencies are copied and
# installed before your actual app code.
ARG WITH_CLOAK=0
COPY requirements-cloak.txt .
RUN if [ "$WITH_CLOAK" = "1" ]; then pip install -r requirements-cloak.txt; fi
# """a build-time switch. Running docker build --build-arg WITH_CLOAK=1 . installs the heavy optional anti-AI-cloak dependencies; otherwise they're skipped, keeping the default image smaller. 
# COPY app ./app, COPY alembic.ini ., COPY migrations ./migrations — now your actual source code goes in, last, because it changes most often and you don't want to invalidate the expensive pip-install cache every time you edit a .py file"""

COPY app ./app
COPY alembic.ini .
COPY migrations ./migrations

# Run as non-root
RUN useradd -m -u 10001 appuser && mkdir -p /data/storage && chown -R appuser /app /data
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD curl -fsS http://localhost:8000/health || exit 1
# One worker per container: each uvicorn worker re-runs the startup lifespan
# (table creation, agent loop), so >1 worker in the same container races to
# create the same tables against a fresh database. Scale via more container
# replicas instead, not more in-process workers.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
