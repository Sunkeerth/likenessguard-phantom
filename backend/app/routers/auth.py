"""
Auth & account endpoints.

POST   /api/v1/auth/register        create an owner account → JWT
POST   /api/v1/auth/login           email + password (OAuth2 form) → JWT
GET    /api/v1/auth/me              current user profile
PUT    /api/v1/auth/me/push-token   mobile app registers its push token
DELETE /api/v1/auth/me              delete account + all face data (right to erasure)
"""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from ..audit import audit
from ..database import get_db
from ..limiter import limiter
from ..models import Role, User
from ..schemas import PushTokenIn, RegisterIn, TokenOut, UserOut
from ..security import create_access_token, get_current_user, hash_password, verify_password
from ..services.vector_store import get_vector_store

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=201)
@limiter.limit("3/minute")
def register(request: Request, body: RegisterIn, db: Session = Depends(get_db)) -> TokenOut:
    """Create a new owner account and return a login token.

    Identity is *not* verified yet — call your KYC provider and set
    `identity_verified=True` before reports are filed in the user's name.
    """
    if db.query(User).filter_by(email=body.email.lower()).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(email=body.email.lower(), full_name=body.full_name.strip(),
                password_hash=hash_password(body.password), role=Role.OWNER)
    db.add(user)
    db.flush()
    audit(db, user.id, "user.register", "user", user.id)
    db.commit()
    return TokenOut(access_token=create_access_token(user))


@router.post("/login", response_model=TokenOut)
@limiter.limit("5/minute")
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)) -> TokenOut:
    """Exchange email (as `username`) + password for a JWT bearer token."""
    user = db.query(User).filter_by(email=form.username.lower()).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    return TokenOut(access_token=create_access_token(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    """Return the logged-in user's profile."""
    return user


@router.put("/me/push-token", status_code=204)
def set_push_token(body: PushTokenIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    """Store the device push token so the owner gets instant Allow/Block alerts."""
    user.push_token = body.push_token
    db.commit()


@router.delete("/me", status_code=204)
def delete_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    """Erase the account and every face template (DPDP / GDPR right to erasure).

    Cases and audit logs are kept with the user id only, for legal record-keeping.
    """
    get_vector_store().delete_user(user.id)
    audit(db, user.id, "user.delete", "user", user.id)
    user.email = f"deleted-{user.id}@invalid"
    user.full_name, user.password_hash, user.push_token = "Deleted user", "!", None
    user.templates.clear()
    user.is_enrolled = False
    db.commit()
