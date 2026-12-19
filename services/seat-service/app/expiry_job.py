"""BR2 background job: every EXPIRY_INTERVAL_SECONDS, release holds whose time has passed.

The sweep is one UPDATE that only matches expired HELD rows (db.expire_holds), so it never
touches a SOLD seat and running it twice, or in several worker processes at once, is harmless.
"""
import asyncio
import logging
import random

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.trace import Link, NonRecordingSpan, SpanContext, TraceFlags

from . import config, expiry_links, rules

log = logging.getLogger("seat-service")
tracer = trace.get_tracer("seat-service.expiry_job")


def _unsampled_parent() -> NonRecordingSpan:
    return NonRecordingSpan(SpanContext(
        trace_id=random.getrandbits(128) or 1,
        span_id=random.getrandbits(64) or 1,
        is_remote=False,
        trace_flags=TraceFlags(TraceFlags.DEFAULT),
    ))


async def _expire() -> int:
    # the DB call blocks, so run it in a worker thread and keep the event loop free
    return (await asyncio.to_thread(rules.expire_holds))["expiredCount"]


async def _sweep_linked(due) -> int:
    links = [Link(ctx, {"booking.id": booking_id}) for booking_id, ctx in due]
    with tracer.start_as_current_span(
        "expiry_job.sweep",
        context=Context(),
        links=links,
        attributes={"expiry.linked_bookings": len(due)},
    ) as span:
        expired = await _expire()
        span.set_attribute("expiry.expired_count", expired)
        if expired:
            log.info("expiry job released %s expired hold(s)", expired)
        return expired


async def _sweep_quiet() -> int:
    with trace.use_span(_unsampled_parent()):
        return await _expire()


async def run_forever() -> None:
    while True:
        try:
            due = expiry_links.pop_due()
            if due:
                await _sweep_linked(due)
            else:
                expired = await _sweep_quiet()
                if expired:
                    log.info("expiry job released %s expired hold(s)", expired)
        except Exception:  # a DB outage must not kill the job; try again next round
            log.exception("expiry job failed; retrying in %ss", config.EXPIRY_INTERVAL_SECONDS)
        await asyncio.sleep(config.EXPIRY_INTERVAL_SECONDS)
