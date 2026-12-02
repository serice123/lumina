"""Term card helpers."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.term import Term
from app.services.document_service import utcnow
from app.core.config import settings


def upsert_term(
    db: Session,
    *,
    doc_id: int,
    name: str,
    definition: str,
    source_ref: dict | None = None,
    user_id: int = settings.default_user_id,
) -> Term:
    row = db.scalar(select(Term).where(Term.user_id == user_id, Term.name == name))
    if row is None:
        now = utcnow()
        row = Term(
            user_id=user_id,
            doc_id=int(doc_id),
            name=name,
            definition=definition,
            source_ref_json=source_ref or {},
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    else:
        row.doc_id = int(doc_id)
        row.definition = definition
        row.source_ref_json = source_ref or {}
        row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return row


def list_terms(db: Session, *, keyword: str | None = None, user_id: int = settings.default_user_id, limit: int = 100) -> list[Term]:
    statement = select(Term).where(Term.user_id == user_id)
    if keyword:
        pattern = "%" + keyword + "%"
        statement = statement.where(or_(Term.name.like(pattern), Term.definition.like(pattern)))
    return list(db.scalars(statement.order_by(Term.id.asc()).limit(max(1, int(limit)))))
