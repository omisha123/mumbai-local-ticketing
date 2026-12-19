from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode


def annotate(attrs: dict) -> None:
    span = trace.get_current_span()
    if span.is_recording():
        for key, value in attrs.items():
            if value is not None:
                span.set_attribute(key, value)


def flag_error(event: str, description: str, attrs: dict) -> None:
    span = trace.get_current_span()
    if span.is_recording():
        for key, value in attrs.items():
            if value is not None:
                span.set_attribute(key, value)
        span.add_event(event, {k: v for k, v in attrs.items() if v is not None})
        span.set_status(Status(StatusCode.ERROR, description))
