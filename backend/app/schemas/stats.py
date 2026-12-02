from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AccuracyQuery(BaseModel):
    group_by: Literal["doc", "type", "term"] = "doc"
    doc_id: int | None = None
    start_date: date | None = None
    end_date: date | None = None


class AccuracyGroup(BaseModel):
    key: str
    total: int = Field(ge=0)
    correct: int = Field(ge=0)
    accuracy: float = Field(ge=0.0, le=1.0)


class AccuracyOut(BaseModel):
    groups: list[AccuracyGroup] = Field(default_factory=list)


class WeakPointQuery(BaseModel):
    top_n: int = Field(default=10, ge=1, le=100)


class WeakPoint(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    name: str | None = None
    term_name: str | None = None
    total: int = Field(default=0, ge=0)
    wrong_count: int = Field(default=0, ge=0)
    accuracy: float | None = Field(default=None, ge=0.0, le=1.0)


class WeakPointsOut(BaseModel):
    points: list[WeakPoint] = Field(default_factory=list)


class StatsOverview(BaseModel):
    total_answers: int = Field(default=0, ge=0)
    average_score: float | None = None
    accuracy: float | None = None
    updated_at: datetime | None = None
