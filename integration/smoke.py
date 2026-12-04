"""Drive the real EC01 daemon from Capstone's authenticated API."""
import argparse
import json
from http.cookiejar import CookieJar
from time import monotonic, sleep
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

from websockets.sync.client import connect


def wait_for(label, observe, accepts, timeout=120):
    deadline = monotonic() + timeout
    latest = None
    while monotonic() < deadline:
        latest = observe()
        if accepts(latest):
            return latest
        sleep(0.25)
    raise RuntimeError(f"{label} timed out. Last observation: {str(latest)[:1000]}")


def run(dashboard, simulator, expect_clean):
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))

    def dashboard_api(path, payload=None, method="GET"):
        request = Request(f"{dashboard}/api{path}", method=method,
                          headers={"Content-Type": "application/json", "Origin": dashboard},
                          data=json.dumps(payload).encode() if payload is not None else None)
        with opener.open(request, timeout=20) as response:
            return json.load(response)

    def world():
        with urlopen(f"{simulator}/api/state?include_camera=0", timeout=5) as response:
            return json.load(response)

    def snapshot():
        return dashboard_api("/dashboard")

    def command(action):
        result = dashboard_api(f"/robots/SS-BOT-01/commands/{action}", method="POST")
        assert result["status"] == "Confirmed", (action, result)
        return result["id"]

    dashboard_api("/auth/login", {"email": "admin@solarsweeper.com", "password": "admin123"}, method="POST")
    cookie = "; ".join(f"{item.name}={item.value}" for item in jar)
    with connect(dashboard.replace("http", "ws", 1) + "/ws/telemetry",
                 additional_headers={"Cookie": cookie}, origin=dashboard, open_timeout=10) as socket:
        assert json.loads(socket.recv(timeout=10))["mqttOnline"]
    native = wait_for("Native idle", world, lambda state: state["fsm_state"] in ("Idle", "Error"))
    if native["fsm_state"] == "Error":
        command("reset")
        wait_for("Reset to idle", world, lambda state: state["fsm_state"] == "Idle")

    if not expect_clean:
        command("start")
        wait_for("Gantry moving", world, lambda state: abs(state["physics"]["v_mm_s"]) > 0.1, timeout=45)
        stop_id = command("stop")
        state = wait_for(
            f"Daemon latch, Pico output inhibition, and modeled settling for {stop_id}",
            world,
            lambda item: item["stop_status"]["request_acknowledged"]
            and item["stop_status"]["outputs_confirmed"] and item["settling"]["physical_settled"],
            timeout=15,
        )
        assert state["stop_status"]["observation_identity"] == {
            "boot_id": str(state["boot_id"]), "session_id": str(state["session_id"]),
        }
        command("reset")
        wait_for("Reset to idle", world, lambda item: item["fsm_state"] == "Idle")

    prior = snapshot()
    old_runs = {row["id"] for row in prior["cleaningHistory"]}
    old_results = {row["id"] for row in prior["sectorResults"]}
    command("start")
    completed = wait_for("Dashboard cleaning history", snapshot,
                         lambda view: any(row["id"] not in old_runs for row in view["cleaningHistory"]),
                         timeout=240)
    sectors = [row for row in completed["sectorResults"] if row["id"] not in old_results]
    assert sectors and all(row["success"] for row in sectors), sectors
    state = world()
    if expect_clean:
        assert not any(row["debris"] for row in sectors), sectors
        assert not any(state["environment"]["water_by_zone_mL"]), state["environment"]
    else:
        assert any(row["action"] == "wet_clean" for row in sectors), sectors
        water = state["environment"]["water_by_zone_mL"]
        assert water[1] > 0 and water[0] == water[2] == 0, water
    print(json.dumps({"qualified": True, "scenario": state["scenario_id"],
                      "new_sector_results": len(sectors),
                      "water_mL": state["environment"]["water_by_zone_mL"]}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dashboard", default="http://127.0.0.1:8000")
    parser.add_argument("--simulator", default="http://sim-edge:8081")
    parser.add_argument("--expect-clean", action="store_true", help="Check a clean or optically invalid scenario")
    args = parser.parse_args()
    run(args.dashboard, args.simulator, args.expect_clean)
