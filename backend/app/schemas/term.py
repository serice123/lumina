from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict
from app.core.config import settings


class TermBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int = settings.default_user_id
    doc_id: int
    name: str
    definition: str
    source_ref: dict[str, Any] | None = None


class TermCreate(TermBase):
    pass


class TermOut(TermBase):
    id: int
    created_at: datetime
