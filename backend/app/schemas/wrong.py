from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ReviewStage
from app.core.config import settings


class WrongItemBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int = settings.default_user_id
    question_id: int
    wrong_count: int = Field(default=1, ge=0)
    stage: ReviewStage | str = ReviewStage.stage_1
    next_review_at: datetime
    mastered: bool = False
    last_wrong_at: datetime


class WrongItemOut(WrongItemBase):
    id: int


class WrongListQuery(BaseModel):
    mastered: bool | None = None
    due_only: bool = False
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
