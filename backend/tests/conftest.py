"""Test setup: isolated SQLite DB, in-memory Qdrant, mock face engine."""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db",
    "QDRANT_URL": ":memory:",
    "STORAGE_DIR": f"{_tmp}/storage",
    "FACE_ENGINE": "mock",
    "JWT_SECRET": "test-secret-0123456789-abcdefghijklmnop",
    "USE_CELERY": "false",
    "RATELIMIT_ENABLED": "0",  # disable rate limiting in tests
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    """One TestClient for the whole session (startup creates tables)."""
    with TestClient(app) as c:
        yield c
