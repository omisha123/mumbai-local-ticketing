"""Business metrics for the Booking service (P3: metrics and money).

Uses only the OpenTelemetry *API*. The MeterProvider and the OTLP exporter are set up by
`opentelemetry-instrument` (see OTEL_* env vars in docker-compose.yml). If the packages are
not installed yet, every call below silently does nothing, so the service never crashes.

CARDINALITY RULE: attributes are only ever from small fixed sets (service, outcome,
status_code, error_code). NEVER put bookingId, seat_no, customerEmail or idem_key here.
IDs belong in traces and logs.
"""
SERVICE = "booking-service"

try:
    from opentelemetry import metrics as _otel_metrics
    _meter = _otel_metrics.get_meter("mlt.booking")
except ImportError:                        # packages not installed yet
    _meter = None


class _Noop:
    def add(self, *a, **k): pass
    def record(self, *a, **k): pass


def _counter(name: str, description: str):
    return _meter.create_counter(name, description=description) if _meter else _Noop()


# Latency buckets in SECONDS (the OTel default buckets are made for milliseconds).
_LATENCY_BUCKETS = [0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10]


def _histogram(name: str, unit: str, description: str):
    if not _meter:
        return _Noop()
    try:
        return _meter.create_histogram(name, unit=unit, description=description,
                                       explicit_bucket_boundaries_advisory=_LATENCY_BUCKETS)
    except TypeError:                      # older opentelemetry-api: default buckets
        return _meter.create_histogram(name, unit=unit, description=description)


# Prometheus names (the exporter adds _total to counters and _seconds to unit "s"):
#   mlt_booking_outcomes_total{service,outcome}
#   mlt_payment_outcomes_total{service,outcome,error_code}
#   mlt_api_errors_total{service,status_code,error_code}          <- 409 / 422 / 404 / 503 ...
#   mlt_idempotent_replays_total{service}
#   mlt_paid_without_ticket_total{service,error_code}              <- REFUND_REQUIRED events
#   mlt_refund_required_inr_total{service}                         <- rupees in limbo
#   mlt_gateway_call_duration_seconds_bucket{service,outcome}
_booking_outcomes = _counter("mlt_booking_outcomes", "Booking state changes by outcome")
_payment_outcomes = _counter("mlt_payment_outcomes", "Payment attempts by outcome")
_api_errors = _counter("mlt_api_errors", "API errors by HTTP status and error code")
_replays = _counter("mlt_idempotent_replays", "Pay requests answered from a saved idempotent response")
_paid_without_ticket = _counter("mlt_paid_without_ticket", "Paid but seats could not be confirmed (REFUND_REQUIRED)")
_refund_inr = _counter("mlt_refund_required_inr", "Rupees paid but not ticketed (money in limbo)")
_gateway_latency = _histogram("mlt_gateway_call_duration", "s", "Payment call latency seen by Booking")


def booking_outcome(outcome: str, count: int = 1) -> None:
    """outcome: held | confirmed | cancelled | expired"""
    if count:
        _booking_outcomes.add(count, {"service": SERVICE, "outcome": outcome})


def payment_outcome(outcome: str, error_code: str = "none") -> None:
    """outcome: approved | failed"""
    _payment_outcomes.add(1, {"service": SERVICE, "outcome": outcome, "error_code": error_code})


def api_error(status_code: int, error_code: str) -> None:
    _api_errors.add(1, {"service": SERVICE, "status_code": str(status_code), "error_code": error_code})


def idempotent_replay() -> None:
    _replays.add(1, {"service": SERVICE})


def paid_without_ticket(amount_inr: float, error_code: str) -> None:
    _paid_without_ticket.add(1, {"service": SERVICE, "error_code": error_code})
    _refund_inr.add(float(amount_inr), {"service": SERVICE})


def gateway_call(seconds: float, outcome: str) -> None:
    """outcome: ok | error"""
    _gateway_latency.record(seconds, {"service": SERVICE, "outcome": outcome})
