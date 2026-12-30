"""
Authentication & authorisation helpers.

- Users authenticate with email/password → JWT bearer token.
- Owners can also act on a case via a short-lived, single-purpose signed link
  (sent by email/push), so they can answer Allow/Block without logging in.
- AI-app partners authenticate with an API key in the `X-API-Key` header.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import ApiClient, Role, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


# ---- Passwords -------------------------------------------------------------
def hash_password(password: str) -> str:
    """Hash a password with bcrypt (salted, slow by design)."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time check of a password against its bcrypt hash."""
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


# ---- JWT -------------------------------------------------------------------
def _encode(payload: dict, minutes: int) -> str:
    """Sign a payload with an expiry `minutes` from now."""
    now = datetime.now(timezone.utc)
    payload = {**payload, "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def _decode(token: str, expected_purpose: str) -> dict:
    """Verify signature/expiry and that the token was issued for `expected_purpose`."""
    try:
        data = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Link or token has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    if data.get("purpose") != expected_purpose:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token not valid for this action")
    return data


def create_access_token(user: User) -> str:
    """Issue a login token for `user`."""
    return _encode({"sub": user.id, "role": user.role, "purpose": "access"}, settings.access_token_minutes)


def create_decision_token(case_id: str, owner_id: str) -> str:
    """Issue a signed link token that lets the owner decide ONE case (Allow/Block)."""
    return _encode(
        {"sub": owner_id, "case": case_id, "purpose": "decision"},
        settings.decision_link_hours * 60,
    )


def read_decision_token(token: str) -> tuple[str, str]:
    """Validate a decision-link token and return (case_id, owner_id)."""
    data = _decode(token, "decision")
    return data["case"], data["sub"]


def create_usage_token(request_id: str, owner_id: str) -> str:
    """Signed link letting the owner answer ONE publish-gate usage request (Allow/Block)."""
    return _encode({"sub": owner_id, "req": request_id, "purpose": "usage"}, settings.usage_request_hours * 60)


def read_usage_token(token: str) -> tuple[str, str]:
    """Validate a usage-link token and return (request_id, owner_id)."""
    data = _decode(token, "usage")
    return data["req"], data["sub"]


# ---- Dependencies ----------------------------------------------------------
def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    """FastAPI dependency: resolve the logged-in user from the bearer token."""
    data = _decode(token, "access")
    user = db.get(User, data["sub"])
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer exists")
    return user


def require_roles(*roles: str):
    """Dependency factory: allow only users whose role is in `roles`.

    Usage: `user: User = Depends(require_roles(Role.REVIEWER, Role.ADMIN))`
    """

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user

    return checker


def require_role(role: str):
    """Compatibility helper for endpoints that require one specific role."""
    return require_roles(role)


require_staff = require_roles(Role.REVIEWER, Role.ADMIN)
require_admin = require_roles(Role.ADMIN)


# ---- API keys (AI-app partners) ---------------------------------------------
def generate_api_key() -> tuple[str, str]:
    """Create a new random API key. Returns (raw_key, sha256_hash). Store only the hash."""
    raw = "lg_" + secrets.token_urlsafe(32)
    return raw, hash_api_key(raw)


def hash_api_key(raw: str) -> str:
    """SHA-256 of an API key (keys are high-entropy, so a fast hash is fine)."""
    return hashlib.sha256(raw.encode()).hexdigest()


def get_api_client(x_api_key: str = Header(..., alias="X-API-Key"), db: Session = Depends(get_db)) -> ApiClient:
    """FastAPI dependency: authenticate an AI-app partner by its `X-API-Key` header."""
    client = db.query(ApiClient).filter_by(key_hash=hash_api_key(x_api_key), is_active=True).first()
    if not client:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")
    return client
