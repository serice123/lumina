"""English word card helpers with cached TTS audio."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.word import Word
from app.services.document_service import utcnow
from app.services.tts_service import synthesize_audio
from app.core.config import settings


def upsert_word(
    db: Session,
    *,
    doc_id: int,
    word: str,
    phonetic: str | None = None,
    meaning: str | None = None,
    explanation: str | None = None,
    user_id: int = settings.default_user_id,
    generate_audio: bool = True,
) -> Word:
    row = db.scalar(select(Word).where(Word.user_id == user_id, Word.word == word))
    if row is None:
        now = utcnow()
        row = Word(
            user_id=user_id,
            doc_id=int(doc_id),
            word=word,
            phonetic=phonetic,
            meaning=meaning,
            explanation=explanation,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        db.flush()
    else:
        row.doc_id = int(doc_id)
        row.phonetic = phonetic
        row.meaning = meaning
        row.explanation = explanation
        row.updated_at = utcnow()
    if generate_audio and not row.audio_path:
        row.audio_path = synthesize_audio(word, word_id=row.id)
    db.commit()
    db.refresh(row)
    return row


def list_words(db: Session, *, user_id: int = settings.default_user_id, limit: int = 100) -> list[Word]:
    return list(
        db.scalars(
            select(Word).where(Word.user_id == user_id).order_by(Word.id.asc()).limit(max(1, int(limit)))
        )
    )
