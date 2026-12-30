"""Audit-trail helper. Every decision that could matter legally is recorded here."""
from sqlalchemy.orm import Session

from .models import AuditLog


def audit(db: Session, actor: str, action: str, entity: str, entity_id: str, **detail) -> None:
    """Append an audit record. Caller is responsible for db.commit().

    Args:
        actor: who did it — a user id, "system", or "client:<api_client_id>".
        action: short verb, e.g. "case.review", "case.decision", "enroll".
        entity: table/kind affected, e.g. "case".
        entity_id: id of the affected row.
        **detail: any extra JSON-serialisable context.
    """
    db.add(AuditLog(actor=actor, action=action, entity=entity, entity_id=entity_id, detail=detail))
