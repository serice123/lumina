from celery import Celery

from app.core.config import settings


celery_app = Celery(
    "study_review",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.tasks.document_tasks", "app.tasks.question_tasks"],
)

celery_app.conf.update(
    task_acks_late=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
    timezone="Asia/Shanghai",
    enable_utc=True,
    result_expires=86400,
)
