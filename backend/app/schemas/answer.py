from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from app.core.config import settings


class AnswerFeedback(BaseModel):
    model_config = ConfigDict(extra="allow")

    correct_points: list[str] = Field(default_factory=list)
    missing_points: list[str] = Field(default_factory=list)
    inaccurate_points: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)


class AnswerCreate(BaseModel):
    user_answer: str
    voice_input: bool = False


class AnswerRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int = settings.default_user_id
    question_id: int
    user_answer: str
    voice_input: bool = False
    score: int | None = Field(default=None, ge=0, le=100)
    is_correct: bool
    feedback: AnswerFeedback | dict[str, Any] | None = None
    answered_at: datetime
    created_at: datetime | None = None


class AnswerResult(BaseModel):
    answer_id: int
    score: int | None = Field(default=None, ge=0, le=100)
    is_correct: bool
    feedback: AnswerFeedback | dict[str, Any] | None = None
    source_ref: dict[str, Any] | None = None
    wrong_item_id: int | None = None
