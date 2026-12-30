"""encrypt_pii_fields_at_rest

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-21 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (table, primary key column, column to encrypt)
_FIELDS = [
    ("users", "id", "full_name"),
    ("users", "id", "push_token"),
    ("cases", "id", "review_note"),
    ("cases", "id", "owner_note"),
    ("cases", "id", "owner_signature"),
    ("usage_requests", "id", "owner_note"),
    ("ai_use_requests", "id", "owner_note"),
]


def _encrypt_existing(conn) -> None:
    """Encrypt whatever plaintext is already in these columns, in place.
    Re-running this is safe: a value that already decrypts cleanly (i.e.
    this migration ran before) is left untouched."""
    from app.services.field_crypto import decrypt_field, encrypt_field

    for table, pk, column in _FIELDS:
        rows = conn.execute(sa.text(f"SELECT {pk}, {column} FROM {table} WHERE {column} IS NOT NULL")).fetchall()
        for row_id, value in rows:
            try:
                decrypt_field(value)
                continue  # already encrypted
            except Exception:
                pass
            conn.execute(sa.text(f"UPDATE {table} SET {column} = :v WHERE {pk} = :id"),
                         {"v": encrypt_field(value), "id": row_id})


def _decrypt_existing(conn) -> None:
    from app.services.field_crypto import decrypt_field

    for table, pk, column in _FIELDS:
        rows = conn.execute(sa.text(f"SELECT {pk}, {column} FROM {table} WHERE {column} IS NOT NULL")).fetchall()
        for row_id, value in rows:
            try:
                plain = decrypt_field(value)
            except Exception:
                continue
            conn.execute(sa.text(f"UPDATE {table} SET {column} = :v WHERE {pk} = :id"), {"v": plain, "id": row_id})


def upgrade() -> None:
    """Upgrade schema."""
    # Ciphertext (salt + 2 nonces + 2 AEAD tags + data, base64-encoded) is
    # longer than the plaintext it replaces — widen the bounded columns.
    # batch_alter_table is required on SQLite, which has no ALTER COLUMN TYPE.
    with op.batch_alter_table('users') as batch_op:
        batch_op.alter_column('full_name', existing_type=sa.String(200), type_=sa.Text())
        batch_op.alter_column('push_token', existing_type=sa.String(500), type_=sa.Text())
    with op.batch_alter_table('cases') as batch_op:
        batch_op.alter_column('owner_signature', existing_type=sa.String(200), type_=sa.Text())

    _encrypt_existing(op.get_bind())


def downgrade() -> None:
    """Downgrade schema."""
    _decrypt_existing(op.get_bind())

    with op.batch_alter_table('users') as batch_op:
        batch_op.alter_column('full_name', existing_type=sa.Text(), type_=sa.String(200))
        batch_op.alter_column('push_token', existing_type=sa.Text(), type_=sa.String(500))
    with op.batch_alter_table('cases') as batch_op:
        batch_op.alter_column('owner_signature', existing_type=sa.Text(), type_=sa.String(200))
