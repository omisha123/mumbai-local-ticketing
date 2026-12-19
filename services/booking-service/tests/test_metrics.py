"""P3 metrics tests: right counters move, and no ID ever ends up in a label."""
from opentelemetry import metrics as otel_metrics
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

_reader = InMemoryMetricReader()
otel_metrics.set_meter_provider(MeterProvider(metric_readers=[_reader]))

PAY = "/api/v1/bookings/{}/pay"
FORBIDDEN = {"bookingId", "booking_id", "seat_no", "customerEmail", "idem_key", "idempotencyKey"}


def pay(client, booking_id, key):
    return client.post(PAY.format(booking_id), headers={"Idempotency-Key": key})


def _points(name):
    """All (attributes, value) data points of one metric recorded so far."""
    data = _reader.get_metrics_data()
    out = []
    for rm in (data.resource_metrics if data else []):
        for sm in rm.scope_metrics:
            for m in sm.metrics:
                if m.name == name:
                    for dp in m.data.data_points:
                        out.append((dict(dp.attributes), getattr(dp, "value", getattr(dp, "sum", 0))))
    return out


def _total(name, **attrs):
    return sum(v for a, v in _points(name) if all(a.get(k) == x for k, x in attrs.items()))


def test_happy_path_counts_held_payment_and_confirmed(client, fake, new_booking):
    held, ok, conf = (_total("mlt_booking_outcomes", outcome="held"),
                      _total("mlt_payment_outcomes", outcome="approved"),
                      _total("mlt_booking_outcomes", outcome="confirmed"))
    b = new_booking()
    assert pay(client, b["bookingId"], "k-metrics-1").status_code == 200
    assert _total("mlt_booking_outcomes", outcome="held") == held + 1
    assert _total("mlt_payment_outcomes", outcome="approved") == ok + 1
    assert _total("mlt_booking_outcomes", outcome="confirmed") == conf + 1
    assert _points("mlt_gateway_call_duration")          # latency histogram recorded


def test_replay_and_409_are_counted(client, fake, new_booking):
    replays = _total("mlt_idempotent_replays")
    b = new_booking()
    pay(client, b["bookingId"], "k-metrics-2")
    pay(client, b["bookingId"], "k-metrics-2")           # same key: saved answer
    assert _total("mlt_idempotent_replays") == replays + 1
    before = _total("mlt_api_errors", status_code="409")
    pay(client, b["bookingId"], "k-metrics-3")           # already CONFIRMED -> 409
    assert _total("mlt_api_errors", status_code="409") == before + 1


def test_refund_required_counts_rupees_in_limbo(client, fake, clock_, new_booking):
    n, inr = _total("mlt_paid_without_ticket"), _total("mlt_refund_required_inr")
    b = new_booking()                                    # 1 seat = Rs 35
    fake.seat_confirm_reject = True
    clock_.advance(29)
    original = fake._payment

    def charge_then_time_passes(body, headers):
        resp = original(body, headers)
        clock_.advance(2)
        return resp
    fake._payment = charge_then_time_passes
    assert pay(client, b["bookingId"], "k-metrics-4").status_code == 409
    assert _total("mlt_paid_without_ticket") == n + 1
    assert _total("mlt_refund_required_inr") == inr + 35.0


def test_no_metric_label_contains_an_id(client, fake, new_booking):
    b = new_booking(email="leak@example.com")
    pay(client, b["bookingId"], "k-metrics-5")
    names = ["mlt_booking_outcomes", "mlt_payment_outcomes", "mlt_api_errors",
             "mlt_idempotent_replays", "mlt_paid_without_ticket", "mlt_refund_required_inr",
             "mlt_gateway_call_duration"]
    for name in names:
        for attrs, _ in _points(name):
            assert not FORBIDDEN & set(attrs), (name, attrs)
            assert all(b["bookingId"] not in str(v) and "leak@" not in str(v) for v in attrs.values())
