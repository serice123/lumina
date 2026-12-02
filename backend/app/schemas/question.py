from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import QuestionType
from app.core.config import settings


class QuestionOption(BaseModel):
    key: str
    text: str


class SourceRef(BaseModel):
    model_config = ConfigDict(extra="allow")

    doc_name: str | None = None
    page: int | None = None
    paragraph: int | None = None


class QuestionBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int = settings.default_user_id
    doc_id: int
    chunk_id: int | str
    type: QuestionType | str
    stem: str
    options: list[QuestionOption] | None = None
    answer: str
    analysis: str | None = None
    source_ref: SourceRef | dict[str, Any]
    difficulty: int | None = Field(default=None, ge=1, le=5)
    is_active: bool = True


class QuestionCreate(QuestionBase):
    pass


class QuestionUpdate(BaseModel):
    stem: str | None = None
    options: list[QuestionOption] | None = None
    answer: str | None = None
    analysis: str | None = None
    source_ref: SourceRef | dict[str, Any] | None = None
    difficulty: int | None = Field(default=None, ge=1, le=5)
    is_active: bool | None = None


class QuestionOut(QuestionBase):
    id: int
    created_at: datetime
