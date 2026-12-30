"""SQLAlchemy column types that encrypt at rest transparently.

Use EncryptedString/EncryptedText for columns that are never filtered or
searched by value (names, notes, tokens, signatures) — see field_crypto.py
for why. A column used in a WHERE/LIKE clause must NOT use these types:
encryption with a random nonce makes equal plaintexts look nothing alike in
storage, so equality/contains lookups would silently stop matching.
"""
from __future__ import annotations

from sqlalchemy import String, Text
from sqlalchemy.types import TypeDecorator

from .services.field_crypto import decrypt_field, encrypt_field


class _EncryptedMixin(TypeDecorator):
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else encrypt_field(value)

    def process_result_value(self, value, dialect):
        return None if value is None else decrypt_field(value)


class EncryptedString(_EncryptedMixin):
    """For a bounded column (e.g. String(200)) holding short encrypted text.
    Stores as Text since ciphertext (base64, plus salt/nonces) is longer
    than the plaintext it replaces."""
    impl = Text


class EncryptedText(_EncryptedMixin):
    """For an unbounded Text column."""
    impl = Text
