from datetime import datetime

from pydantic import BaseModel, ConfigDict
from app.core.config import settings


class WordBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int = settings.default_user_id
    doc_id: int
    word: str
    phonetic: str | None = None
    meaning: str | None = None
    explanation: str | None = None
    audio_path: str | None = None


class WordCreate(WordBase):
    pass


class WordOut(WordBase):
    id: int
    audio_url: str | None = None
    created_at: datetime


class TTSCreate(BaseModel):
    word_id: int | None = None
    text: str | None = None
    voice: str | None = None
    speed: float = 1.0


class TTSOut(BaseModel):
    audio_url: str
