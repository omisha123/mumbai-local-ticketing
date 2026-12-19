"""JSON logs to the console, with the correlation id on every line."""
import logging
import sys
from contextvars import ContextVar

from opentelemetry import trace
from opentelemetry._logs import get_logger_provider
from opentelemetry.sdk._logs import LoggingHandler
from pythonjsonlogger import jsonlogger

correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="-")


class _CorrelationFilter(logging.Filter):
    def filter(self, record):
        record.correlationId = correlation_id_var.get()
        booking_id = getattr(record, "bookingId", None)
        if booking_id is not None and not hasattr(record, "booking.id"):
            setattr(record, "booking.id", booking_id)
        return True


class _TraceJsonFormatter(jsonlogger.JsonFormatter):
    def add_fields(self, log_record, record, message_dict):
        super().add_fields(log_record, record, message_dict)
        ctx = trace.get_current_span().get_span_context()
        if ctx.is_valid:
            log_record["trace_id"] = format(ctx.trace_id, "032x")
            log_record["span_id"] = format(ctx.span_id, "016x")


def setup_logging(service_name: str) -> logging.Logger:
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(
        _TraceJsonFormatter("%(asctime)s %(levelname)s %(name)s %(correlationId)s %(message)s")
    )
    otlp = LoggingHandler(level=logging.INFO, logger_provider=get_logger_provider())
    logger = logging.getLogger(service_name)
    logger.handlers = [console, otlp]
    logger.filters = [_CorrelationFilter()]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger
