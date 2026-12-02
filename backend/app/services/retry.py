"""Shared retry helper for external model calls."""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from typing import TypeVar

from app.core.config import settings

T = TypeVar("T")


_RETRY_BASE_DELAY = 0.25
_RETRY_MAX_DELAY = 1.0


def retry_call(func: Callable[[], T], attempts: int | None = None) -> T:
    """Call func with bounded exponential backoff and jitter.

    Delays are short and capped so a failed external call never stalls the
    request path for long. Keeps the synchronous API used by Celery tasks.
    """
    total = max(1, int(attempts if attempts is not None else settings.model_retry_times))
    last: Exception | None = None
    for index in range(total):
        try:
            return func()
        except Exception as exc:
            last = exc
            if index + 1 < total:
                delay = min(_RETRY_BASE_DELAY * (2 ** index), _RETRY_MAX_DELAY)
                time.sleep(delay * (0.8 + 0.4 * random.random()))
    assert last is not None
    raise last
