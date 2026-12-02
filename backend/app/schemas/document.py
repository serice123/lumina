from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import GenerationStatus, ParseStatus
from app.core.config import settings


class DocumentBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    filename: str = Field(max_length=255)
    format: str = Field(max_length=16)
    size_bytes: int = Field(ge=0)
    uploaded_at: datetime
    parse_status: ParseStatus | str
    generation_status: GenerationStatus | str
    chunk_count: int = Field(default=0, ge=0)
    error_message: str | None = None


class DocumentCreate(DocumentBase):
    user_id: int = settings.default_user_id
    stored_path: str = Field(max_length=500)


class DocumentUpdate(BaseModel):
    filename: str | None = Field(default=None, max_length=255)
    parse_status: ParseStatus | str | None = None
    generation_status: GenerationStatus | str | None = None
    chunk_count: int | None = Field(default=None, ge=0)
    error_message: str | None = None


class DocumentOut(DocumentBase):
    id: int
    user_id: int = settings.default_user_id


class DocumentStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    parse_status: ParseStatus | str
    generation_status: GenerationStatus | str
    progress: int = Field(default=0, ge=0, le=100)
    error_message: str | None = None
