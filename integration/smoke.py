"""Drive EC01, EC02, and EC03 daemons independently from Capstone's authenticated API."""
import argparse
import json
from http.cookiejar import CookieJar
from time import monotonic, sleep
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

from websockets.sync.client import connect

EXPECTED_MACHINES = (
    ("ec01", "SS-BOT-01", "img:dirty"),
    ("ec02", "SS-BOT-02", "img:soiled"),
    ("ec03", "SS-BOT-03", "img:bird_droppings"),
)


def wait_for(label, observe, accepts, timeout=180):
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
        request = Request(
            f"{dashboard}/api{path}",
            method=method,
            headers={"Content-Type": "application/json", "Origin": dashboard},
            data=json.dumps(payload).encode() if payload is not None else None,
        )
        with opener.open(request, timeout=25) as response:
            return json.load(response)

    def machine_state(machine_id):
        with urlopen(f"{simulator}/api/machines/{machine_id}/state?include_camera=0", timeout=5) as response:
            return json.load(response)

    def all_machines():
        with urlopen(f"{simulator}/api/machines", timeout=5) as response:
            return {m["machine_id"]: m for m in json.load(response)["machines"]}

    def snapshot():
        return dashboard_api("/dashboard")

    def command(robot_id, action):
        result = dashboard_api(f"/robots/{robot_id}/commands/{action}", method="POST")
        assert result["status"] == "Confirmed", (robot_id, action, result)
        return result["id"]

    dashboard_api("/auth/login", {"email": "admin@solarsweeper.com", "password": "admin123"}, method="POST")
    cookie = "; ".join(f"{item.name}={item.value}" for item in jar)
    with connect(
        dashboard.replace("http", "ws", 1) + "/ws/telemetry",
        additional_headers={"Cookie": cookie},
        origin=dashboard,
        open_timeout=10,
    ) as socket:
        assert json.loads(socket.recv(timeout=10))["mqttOnline"]

    # Verify simulator exposes all 3 configured machines and wait until all 3 boot cleanly.
    sim_map = all_machines()
    for mid, uid, expected_style in EXPECTED_MACHINES:
        assert mid in sim_map, (mid, sim_map.keys())
        assert sim_map[mid]["device_uid"] == uid, sim_map[mid]
        assert sim_map[mid]["panel_style"] == expected_style, sim_map[mid]

        native = wait_for(f"{mid} native idle/error", lambda m=mid: machine_state(m),
                          lambda s: s["fsm_state"] in ("Idle", "Error"), timeout=180)
        if native["fsm_state"] == "Error":
            command(uid, "reset")
            wait_for(f"{mid} reset to idle", lambda m=mid: machine_state(m),
                     lambda s: s["fsm_state"] == "Idle", timeout=60)

    # Confirm Dashboard lists all 3 robots + live maintenance fields.
    ready_snap = wait_for(
        "Dashboard 3-robot online + maintenance fields",
        snapshot,
        lambda view: len(view["robots"]) == 3 and all(
            r["online"] and r["status"] == "Idle"
            and r["sweptAreaPct"] is not None and r["modelCleanlinessPct"] is not None and r["reservoirMl"] is not None
            for r in view["robots"]
        ),
        timeout=30,
    )

    if not expect_clean:
        # Test independent emergency stop + reset on EC01 while EC02 & EC03 remain Idle.
        command("SS-BOT-01", "start")
        wait_for("EC01 moving", lambda: machine_state("ec01"), lambda s: abs(s["physics"]["v_mm_s"]) > 0.1, timeout=45)
        stop_id = command("SS-BOT-01", "stop")
        ec01_stop = wait_for(
            f"EC01 stop evidence {stop_id}",
            lambda: machine_state("ec01"),
            lambda item: item["stop_status"]["request_acknowledged"]
            and item["stop_status"]["outputs_confirmed"] and item["settling"]["physical_settled"],
            timeout=20,
        )
        assert ec01_stop["stop_status"]["observation_identity"] == {
            "boot_id": str(ec01_stop["boot_id"]), "session_id": str(ec01_stop["session_id"]),
        }
        other_view = snapshot()
        for uid in ("SS-BOT-02", "SS-BOT-03"):
            r = next(item for item in other_view["robots"] if item["id"] == uid)
            assert r["status"] == "Idle", r
        command("SS-BOT-01", "reset")
        wait_for("EC01 reset to idle", lambda: machine_state("ec01"), lambda s: s["fsm_state"] == "Idle", timeout=60)

    # Test independent cleaning cycle + sector pause/resume on EC02 while EC01 & EC03 stay Idle.
    prior = snapshot()
    old_runs = {row["id"] for row in prior["cleaningHistory"]}
    old_results = {row["id"] for row in prior["sectorResults"]}

    command("SS-BOT-02", "start")
    ec02_robot = next(r for r in prior["robots"] if r["id"] == "SS-BOT-02")
    if ec02_robot.get("supportsPause"):
        command("SS-BOT-02", "pause")
        paused_view = wait_for(
            "EC02 Paused",
            snapshot,
            lambda view: any(r["id"] == "SS-BOT-02" and r["status"] == "Paused" for r in view["robots"]),
            timeout=45,
        )
        for uid in ("SS-BOT-01", "SS-BOT-03"):
            assert next(r for r in paused_view["robots"] if r["id"] == uid)["status"] == "Idle"
        command("SS-BOT-02", "resume")

    done_ec02 = wait_for(
        "EC02 cleaning completion",
        snapshot,
        lambda view: any(
            row["id"] not in old_runs and row["robot"] == "EC02 Sweeper"
            for row in view["cleaningHistory"]
        ),
        timeout=240,
    )
    ec02_sectors = [row for row in done_ec02["sectorResults"] if row["id"] not in old_results and row["robot"] == "EC02 Sweeper"]
    assert ec02_sectors and all(row["success"] for row in ec02_sectors), ec02_sectors
    ec02_dash = next(r for r in done_ec02["robots"] if r["id"] == "SS-BOT-02")
    assert (ec02_dash["sweptAreaPct"] or 0.0) > 0.0, ec02_dash

    # Test concurrent independent execution on EC01 and EC03.
    old_runs_2 = {row["id"] for row in done_ec02["cleaningHistory"]}
    command("SS-BOT-01", "start")
    command("SS-BOT-03", "start")
    done_all = wait_for(
        "EC01 and EC03 concurrent completion",
        snapshot,
        lambda view: {
            row["robot"] for row in view["cleaningHistory"] if row["id"] not in old_runs_2
        } >= {"EC01 Sweeper", "EC03 Sweeper"},
        timeout=240,
    )

    summary = {
        "qualified": True,
        "machines": {
            r["id"]: {
                "status": r["status"],
                "sweptAreaPct": r["sweptAreaPct"],
                "modelCleanlinessPct": r["modelCleanlinessPct"],
                "waterUsedMl": r["waterUsedMl"],
                "reservoirMl": r["reservoirMl"],
            }
            for r in done_all["robots"]
        },
        "ec02_new_sector_results": len(ec02_sectors),
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dashboard", default="http://127.0.0.1:8000")
    parser.add_argument("--simulator", default="http://sim-edge:8081")
    parser.add_argument("--expect-clean", action="store_true", help="Skip abort/reset test")
    args = parser.parse_args()
    run(args.dashboard, args.simulator, args.expect_clean)
