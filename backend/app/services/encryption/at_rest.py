"""
Local Guard — Storage layer ("SSD / hard drive" in the pitch).

What's real: data passed through here is cascade-encrypted (AES-256-GCM then
ChaCha20-Poly1305, independent keys — see ../field_crypto.py) before it ever
reaches disk, and reading it back for an automated caller requires the
consent gate's approval first.

What's pitch framing, not mechanism: the drive itself doesn't know or
enforce any of this — a disk just stores bytes. The protection is that the
bytes it stores are ciphertext, and the only thing that ever turns them back
into plaintext is this module, which checks with the consent gate first.
"""
from __future__ import annotations

from ..field_crypto import decrypt_field, encrypt_field
from .consent_gate import CallerKind, require_approval


def write_guarded(plaintext: str) -> str:
    """Encrypt before persisting. Writing needs no approval — only an
    automated read of it back does."""
    return encrypt_field(plaintext)


def read_guarded(resource: str, stored: str, reason: str, *, caller: CallerKind, requested_by: str) -> str:
    """Decrypt previously-guarded data. For an automated caller this blocks
    on consent_gate.require_approval() first; a human caller (their own
    session) passes straight through."""
    require_approval(resource, reason, caller=caller, requested_by=requested_by)
    return decrypt_field(stored)
