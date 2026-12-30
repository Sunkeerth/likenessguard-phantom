"""
Local Guard — a consent-gated encryption layer for data this app holds on
behalf of a user: nothing automated (an AI agent, a scheduled job, a script)
ever decrypts it without a live person approving that specific read first.

See consent_gate.py for the real mechanism and an honest read of what the
"CPU / GPU / SSD / hard-drive" pitch actually maps to.
"""
from .at_rest import read_guarded, write_guarded
from .consent_gate import CallerKind, get_consent_gate, require_approval
from .in_use import secure_scope

__all__ = [
    "CallerKind", "get_consent_gate", "require_approval",
    "read_guarded", "write_guarded", "secure_scope",
]
