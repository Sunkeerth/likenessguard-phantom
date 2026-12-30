"""
Consent Gate — the real mechanism behind the "CPU / GPU / SSD / hard-drive —
no AI can enter" pitch.

Read literally, that pitch promises something no one can honestly build: no
software running on a machine can wall off that same machine's own CPU, GPU
or disk from another process with the same privileges. That's not a gap in
this implementation — it's not a real property of computers, and claiming it
would be lying to whoever buys the pitch.

What IS real and worth selling: every one of this project's encrypted reads
already funnels through one choke point — this module. A human using their
own logged-in session walks straight through it, same as any other endpoint
they're authorized for. Anything automated — the closed-loop agent, a
scheduled job, a future integration, an AI model acting on the user's data
without them in the loop that moment — has to stop here and wait for a real
person to approve *that specific request* before the data decrypts. No
standing grant, no "approved once, trusted forever": each read is its own
ask, with its own reason shown to the user, and it expires if nobody answers.

Map this to the sales pitch's layers like this:
  "CPU"          -> in_use.py   — decrypted bytes live in a scrubbed buffer,
                                   for the shortest time this process can
                                   manage, never left for later
  "GPU"          -> in_use.py   — same buffer discipline for anything handed
                                   to a model/accelerator; this process still
                                   can't reach INSIDE a GPU's own memory, so
                                   say "minimizes exposure," not "blocks GPU access"
  "SSD/hard drive" -> at_rest.py — ciphertext on disk, cascade AES-256-GCM +
                                   ChaCha20-Poly1305 (field_crypto.py)
  "Must ask the user" -> this file — the actual new behavior: an automated
                                   caller blocks until a human decides
"""
from __future__ import annotations

import enum
import logging
import secrets
import threading
import time
from dataclasses import dataclass

log = logging.getLogger(__name__)

_DEFAULT_TTL_SECONDS = 300  # an un-answered request expires — it never silently becomes "approved"


class CallerKind(str, enum.Enum):
    HUMAN = "human"          # a real logged-in user's own request
    AUTOMATED = "automated"  # agent loop, script, scheduled job — no person attached to this call


class ApprovalStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"


@dataclass
class ApprovalRequest:
    id: str
    resource: str        # what's being accessed, e.g. "user:abc123:face_template"
    reason: str           # why — shown to the user verbatim, in plain language
    requested_by: str      # which process/agent/task is asking
    created_at: float
    ttl_seconds: int = _DEFAULT_TTL_SECONDS
    status: ApprovalStatus = ApprovalStatus.PENDING
    decided_at: float | None = None


class ConsentGate:
    """Holds pending approval requests in memory for this process. The REST
    API (routers/local_guard.py) is how a user's own browser session sees
    and answers them — this class has no opinion about transport."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests: dict[str, ApprovalRequest] = {}

    def request_access(self, resource: str, reason: str, requested_by: str,
                        ttl_seconds: int = _DEFAULT_TTL_SECONDS) -> ApprovalRequest:
        req = ApprovalRequest(id=secrets.token_urlsafe(16), resource=resource, reason=reason,
                               requested_by=requested_by, created_at=time.time(), ttl_seconds=ttl_seconds)
        with self._lock:
            self._requests[req.id] = req
        log.info("consent_gate: %s requests access to %s — %s", requested_by, resource, reason)
        return req

    def decide(self, request_id: str, approved: bool) -> ApprovalRequest:
        with self._lock:
            req = self._requests.get(request_id)
            if not req:
                raise KeyError(f"no such approval request: {request_id}")
            if req.status == ApprovalStatus.PENDING:
                req.status = ApprovalStatus.APPROVED if approved else ApprovalStatus.DENIED
                req.decided_at = time.time()
            return req

    def wait_for_decision(self, request_id: str, poll_interval: float = 0.5) -> ApprovalStatus:
        """Block the calling (automated) code path until a human decides, or the request expires."""
        while True:
            with self._lock:
                req = self._requests.get(request_id)
                if not req:
                    return ApprovalStatus.EXPIRED
                if req.status != ApprovalStatus.PENDING:
                    return req.status
                if time.time() - req.created_at > req.ttl_seconds:
                    req.status = ApprovalStatus.EXPIRED
                    return ApprovalStatus.EXPIRED
            time.sleep(poll_interval)

    def pending(self) -> list[ApprovalRequest]:
        with self._lock:
            return [r for r in self._requests.values() if r.status == ApprovalStatus.PENDING]

    def get(self, request_id: str) -> ApprovalRequest | None:
        with self._lock:
            return self._requests.get(request_id)


_gate: ConsentGate | None = None


def get_consent_gate() -> ConsentGate:
    global _gate
    if _gate is None:
        _gate = ConsentGate()
    return _gate


def require_approval(resource: str, reason: str, *, caller: CallerKind, requested_by: str,
                      ttl_seconds: int = _DEFAULT_TTL_SECONDS) -> None:
    """Call this before decrypting/reading guarded data.

    A human caller passes straight through — they're already authenticated
    by this app's own login, same as every other endpoint. An automated
    caller (caller=CallerKind.AUTOMATED) blocks here until a real person
    approves THIS specific request, or it expires. Raises PermissionError
    if it isn't approved.
    """
    if caller == CallerKind.HUMAN:
        return
    gate = get_consent_gate()
    req = gate.request_access(resource, reason, requested_by, ttl_seconds=ttl_seconds)
    status = gate.wait_for_decision(req.id)
    if status != ApprovalStatus.APPROVED:
        raise PermissionError(f"access to {resource!r} by {requested_by!r} not approved (status={status.value})")
