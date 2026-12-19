# Demo runbook (P4): alert -> metric -> exemplar -> trace -> Loki log -> bookingId -> INR

Open before starting: Grafana http://localhost:3000, storefront http://localhost:8080. Terminal in repo root.

## 0. Setup (before judges arrive)
1. `docker compose up --build -d`, wait until all containers are healthy.
2. `python scripts/rush_hour_sim.py --mode steady --rps 2 --duration 600` in a spare terminal (baseline traffic).
3. Grafana: Alerting > Alert rules shows 6 rules, all Normal. Dashboards folder "Mumbai Local SRE" has 4 dashboards.
4. mcp-grafana client connected (docs/p4-mcp-grafana.md).

## 1. The money-in-limbo story (about 3 minutes)
1. Cause the fault: `curl -X POST localhost:8005/admin/mode -H 'content-type: application/json' -d '{"mode":"limbo"}'`, then `python scripts/rush_hour_sim.py --mode rush --rps 3 --duration 120`.
2. **Alert:** within ~2 minutes "Paid without ticket" (and/or REFUND_REQUIRED) fires. Open it, read the summary.
3. **Metric:** dashboard "Money at risk": INR at risk tile and the limbo table lists bookingId + INR.
4. **Exemplar:** dashboard "RED", p99 latency panel, click an exemplar dot near the spike.
5. **Trace:** Tempo opens. Point at the slow hop (payment -> mock-gateway), the MySQL spans, and the expiry_job span link back to the booking trace.
6. **Loki log:** on the span click "Logs for this span". Find the REFUND_REQUIRED line with bookingId and amount.
7. **Answer:** say root cause (gateway approved after the hold expired), failing hop (payment -> seat confirm), bookingId, INR from the log/table.
8. Restore: `curl -X POST localhost:8005/admin/mode -H 'content-type: application/json' -d '{"mode":"ok"}'`.

## 2. mcp-grafana live diagnosis
Ask the MCP client, in order: "List firing alerts." -> "Query Prometheus for gateway error ratio over the last 15m." -> "Search Tempo for error traces from mock-gateway." -> "Find REFUND_REQUIRED logs in Loki and give bookingId and amount." Read the answers against the Grafana screens.

## 3. If judges inject a mystery fault
Order: Telemetry health (is data flowing?) -> RED (which service errors/slow?) -> exemplar -> trace (failing hop) -> Loki (bookingId) -> Money dashboard (INR). Gateway modes: down, slow, flaky, limbo, mystery.

## 4. Other faults to have ready (scripts/chaos_proof.py)
| Fault | Command | Expect |
|---|---|---|
| Gateway down | `docker stop mock-gateway` | gateway burn alert, 503 spike in RED |
| Gateway slow | mode `slow` | burn alert, p99 up, hold-expiry rises |
| DB slowdown | table lock via chaos script | latency up on seat/booking MySQL spans |
| Expiry stalled | `docker pause seat-service` | hold-expiry alert |
| Duplicate retries | `--mode chaos` | 409/422 climb but NO alert (by design) |

## 5. After every run
Restore gateway to `ok`, unpause/start containers, confirm all alerts return to Normal, and fill chaos_results.md.
