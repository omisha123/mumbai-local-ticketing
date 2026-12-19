import argparse
import json
import sys
import urllib.parse
import urllib.request

REQUIRED = {"booking-service", "seat-service", "payment-service", "mock-gateway", "notification-service"}


def get(url):
    with urllib.request.urlopen(url, timeout=15) as resp:
        return json.load(resp)


def spans_of(trace):
    for batch in trace.get("batches", []):
        attrs = {}
        for a in batch.get("resource", {}).get("attributes", []):
            attrs[a["key"]] = next(iter(a["value"].values()), None)
        service = attrs.get("service.name")
        for scope in batch.get("scopeSpans", batch.get("instrumentationLibrarySpans", [])):
            for span in scope.get("spans", []):
                yield service, span


def has_db(span):
    return any(a["key"] == "db.system" for a in span.get("attributes", []))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tempo", default="http://localhost:3200")
    parser.add_argument("--mode", choices=["booking", "expiry"], default="booking")
    parser.add_argument("--out", default="docs/example-trace.json")
    parser.add_argument("--limit", type=int, default=30)
    args = parser.parse_args()

    if args.mode == "booking":
        query = '{ resource.service.name = "notification-service" }'
    else:
        query = '{ name = "expiry_job.sweep" }'

    url = f"{args.tempo}/api/search?" + urllib.parse.urlencode({"q": query, "limit": args.limit})
    for hit in get(url).get("traces", []):
        trace = get(f"{args.tempo}/api/traces/{hit['traceID']}")
        trace = trace.get("trace", trace)
        spans = list(spans_of(trace))
        services = {service for service, _ in spans}
        if args.mode == "booking":
            ok = REQUIRED <= services and any(has_db(span) for _, span in spans)
        else:
            ok = any(span.get("links") for _, span in spans)
        if ok:
            with open(args.out, "w") as f:
                json.dump(trace, f, indent=2)
            print(f"saved {hit['traceID']} to {args.out}")
            print("services:", ", ".join(sorted(s for s in services if s)))
            return 0

    print("no matching trace found", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
