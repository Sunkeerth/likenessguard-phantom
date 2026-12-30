"""
Local Guard — Compute layer ("CPU / GPU" in the pitch).

What's real: once the consent gate has cleared, decrypted bytes live in a
mutable buffer this code controls directly, for the shortest time it can
manage, and that buffer is explicitly overwritten before it's released —
not left for the garbage collector, a core dump, or a swapped page to still
hold a copy of later.

What's pitch framing, not mechanism: no application-level Python code can
reach into a CPU's cache lines or a GPU's VRAM and force erasure there —
that's hardware/driver territory (what AMD SEV, Intel SGX and ARM TrustZone
actually do), not something this process can promise. This buys the best a
normal process can: a minimal, explicit exposure window in memory it owns.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from ..field_crypto import zero


@contextmanager
def secure_scope(plaintext: str) -> Iterator[bytearray]:
    """Yield `plaintext` as a mutable buffer, zeroed on exit (success or not).
    Use this around the actual processing step — decode it, use it, let the
    `with` block end — rather than holding the plain string any longer than
    that."""
    buf = bytearray(plaintext.encode())
    try:
        yield buf
    finally:
        zero(buf)
