"""
Local Guard API — lets a user see and answer the consent gate's pending
requests (services/encryption/consent_gate.py): any automated access to
their encrypted data stops there until they say yes here.

Endpoints:
  GET  /api/v1/local-guard/pending     — requests waiting on a decision
  POST /api/v1/local-guard/{id}/decide — approve or deny one
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..models import User
from ..security import get_current_user
from ..services.encryption.consent_gate import ApprovalStatus, get_consent_gate

router = APIRouter(prefix="/api/v1/local-guard", tags=["local-guard"])

AnyUser = Annotated[User, Depends(get_current_user)]


class ApprovalOut(BaseModel):
    id: str
    resource: str
    reason: str
    requested_by: str
    status: str
    created_at: float
    ttl_seconds: int


class DecisionIn(BaseModel):
    approve: bool


def _to_out(req) -> ApprovalOut:
    return ApprovalOut(id=req.id, resource=req.resource, reason=req.reason, requested_by=req.requested_by,
                        status=req.status.value, created_at=req.created_at, ttl_seconds=req.ttl_seconds)


@router.get("/pending", response_model=list[ApprovalOut])
def list_pending(_: AnyUser) -> list[ApprovalOut]:
    return [_to_out(r) for r in get_consent_gate().pending()]


@router.post("/{request_id}/decide", response_model=ApprovalOut)
def decide(request_id: str, body: DecisionIn, _: AnyUser) -> ApprovalOut:
    gate = get_consent_gate()
    if gate.get(request_id) is None:
        raise HTTPException(404, "no such approval request (it may have already expired)")
    req = gate.decide(request_id, body.approve)
    if req.status == ApprovalStatus.EXPIRED:
        raise HTTPException(409, "this request already expired before it was answered")
    return _to_out(req)
