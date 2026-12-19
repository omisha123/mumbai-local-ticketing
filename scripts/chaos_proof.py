"""P4 chaos runner: injects faults one at a time and records detection.

Usage: python scripts/chaos_proof.py [--only gateway_down,...] [--wait 240]
Needs: docker CLI, httpx, a running stack. Writes chaos_results.md.
Detection = first firing alert in Grafana (/api/prometheus/grafana/api/v1/rules).
Root-cause column is filled by hand after diagnosing from Grafana/mcp-grafana alone.
"""
import argparse, subprocess, sys, time, httpx

GRAFANA = "http://localhost:3000"
GATEWAY = "http://localhost:8005"
SIM = [sys.executable, "scripts/rush_hour_sim.py"]


def sh(cmd):
    return subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True)


def gateway_mode(mode):
    httpx.post(f"{GATEWAY}/admin/mode", json={"mode": mode}, timeout=5)


def traffic(mode="steady", rps=3, secs=60):
    return subprocess.Popen(SIM + ["--mode", mode, "--rps", str(rps), "--duration", str(secs)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def firing():
    try:
        r = httpx.get(f"{GRAFANA}/api/prometheus/grafana/api/v1/rules", timeout=5).json()
        return {x["name"] for g in r["data"]["groups"] for x in g["rules"] if x.get("state") == "firing"}
    except Exception:
        return set()


def sql(q):
    sh(["docker", "exec", "ticket-mysql", "mysql", "-uroot", "-prootpass", "-e", q])

FAULTS = {
  "gateway_down":  (lambda: sh("docker stop mock-gateway"), lambda: sh("docker start mock-gateway"), "rush"),
  "gateway_slow":  (lambda: gateway_mode("slow"), lambda: gateway_mode("ok"), "steady"),
  "gateway_flaky": (lambda: gateway_mode("flaky"), lambda: gateway_mode("ok"), "steady"),
  "dup_retries":   (lambda: None, lambda: None, "chaos"),          # chaos mode is the duplicate/409 storm
  "db_slowdown":   (lambda: sql("SELECT SLEEP(1)") or sh("docker exec -d ticket-mysql mysql -uroot -prootpass -e \"LOCK TABLES seat_db.seats WRITE; SELECT SLEEP(90); UNLOCK TABLES;\""),
                    lambda: None, "steady"),
  "expiry_stalled":(lambda: sh("docker pause seat-service"), lambda: sh("docker unpause seat-service"), "steady"),
  "expiry_race":   (lambda: gateway_mode("limbo"), lambda: gateway_mode("ok"), "rush"),  # approval lands after hold expires
}

ap = argparse.ArgumentParser()
ap.add_argument("--only", default=",".join(FAULTS))
ap.add_argument("--wait", type=int, default=240, help="max seconds to wait for an alert")
a = ap.parse_args()

rows = []
for name in a.only.split(","):
    inject, restore, mode = FAULTS[name]
    baseline = firing()
    print(f"== {name}: injecting"); t0 = time.time(); inject()
    sim = traffic(mode, secs=a.wait)
    hit = None
    while time.time() - t0 < a.wait and not hit:
        time.sleep(5); new = firing() - baseline
        if new: hit = (sorted(new), round(time.time() - t0))
    sim.terminate(); restore()
    rows.append((name, ", ".join(hit[0]) if hit else "NONE", f"{hit[1]}s" if hit else "-"))
    print(f"   alert={rows[-1][1]} detect={rows[-1][2]}; cooling down 90s"); time.sleep(90)

with open("chaos_results.md", "w") as f:
    f.write("| fault | alert fired | detection time | root cause found from Grafana alone | failing hop / bookingId / INR |\n|---|---|---|---|---|\n")
    for n, al, dt in rows:
        f.write(f"| {n} | {al} | {dt} | (fill in) | (fill in) |\n")
print("wrote chaos_results.md")
