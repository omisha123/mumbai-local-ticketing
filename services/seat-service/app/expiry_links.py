import threading
import time

from opentelemetry import trace
from opentelemetry.trace import SpanContext

from . import config

_lock = threading.Lock()
_pending: dict[str, tuple[SpanContext, float]] = {}


def track(booking_id: str) -> None:
    ctx = trace.get_current_span().get_span_context()
    if not ctx.is_valid:
        return
    with _lock:
        _pending[booking_id] = (ctx, time.time() + config.HOLD_SECONDS)


def forget(booking_id: str) -> None:
    with _lock:
        _pending.pop(booking_id, None)


def pop_due(grace_seconds: float = 1.0) -> list[tuple[str, SpanContext]]:
    cutoff = time.time() - grace_seconds
    with _lock:
        due_ids = [bid for bid, (_, expires) in _pending.items() if expires <= cutoff]
        return [(bid, _pending.pop(bid)[0]) for bid in due_ids]
