from enum import Enum


class ParseStatus(str, Enum):
    uploaded = "uploaded"
    parsing = "parsing"
    parsed = "parsed"
    chunked = "chunked"
    embedded = "embedded"
    failed = "failed"
    pending_media = "pending_media"


class GenerationStatus(str, Enum):
    idle = "idle"
    generating = "generating"
    paused = "paused"
    completed = "completed"
    failed = "failed"


class QuestionType(str, Enum):
    qa = "qa"
    fill_blank = "fill_blank"
    choice = "choice"


class TaskStatus(str, Enum):
    queued = "queued"
    running = "running"
    paused = "paused"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class ReviewStage(str, Enum):
    stage_1 = "stage_1"
    stage_2 = "stage_2"
    stage_3 = "stage_3"
    mastered = "mastered"
