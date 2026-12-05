"""Exercise the running Capstone demo, including a real MQTT round trip."""
import argparse
import json
from datetime import date, datetime, timedelta
from http.cookiejar import CookieJar
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener
from zoneinfo import ZoneInfo

from websockets.sync.client import connect


def run(base):
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))

    def request(path, method="GET", payload=None, expected=200):
        req = Request(base + "/api" + path, method=method, headers={"Content-Type": "application/json"},
                      data=json.dumps(payload).encode() if payload is not None else None)
        try:
            with opener.open(req, timeout=20) as response:
                assert response.status == expected, response.status
                return json.load(response) if response.status != 204 else None
        except HTTPError as exc:
            if exc.code != expected:
                raise AssertionError(f"{method} {path}: {exc.code} {exc.read().decode()}") from exc

    status = request("/health")
    assert status["mode"] == "demo", "Run against a demo rig with mock hardware only"
    request("/dashboard", expected=401)
    request("/auth/login", "POST", {"email": "admin@solarsweeper.com", "password": "invalid"}, expected=401)
    request("/auth/login", "POST", {"email": "admin@solarsweeper.com", "password": "admin123", "remember": True})
    cookie = "; ".join(f"{item.name}={item.value}" for item in jar)
    socket_url = base.replace("http", "ws", 1) + "/ws/telemetry"

    def wait_for(predicate, timeout=20):
        deadline = monotonic() + timeout
        while monotonic() < deadline:
            view = request("/dashboard")
            if predicate(view):
                return view
            sleep(0.2)
        raise AssertionError(f"Dashboard did not reach requested state: {view['robots']}")

    snapshot = wait_for(lambda view: view["mqttOnline"] and any(r["online"] for r in view["robots"]), timeout=40)
    assert snapshot["telemetry"] and snapshot["weather"]
    generation = request("/generation?days=30")
    assert generation
    recording = snapshot.get("recording")
    if recording:
        assert len(generation) == 30 and any(point["actualPower"] > 0 for point in generation)
        assert all(device["status"] == "Recorded" for device in snapshot["devices"] if device["type"] == "Energy Meter")
        assert snapshot["soilingStudy"]["samples"] > 0
        end = datetime.fromisoformat(recording["end"]).astimezone(ZoneInfo(snapshot["settings"]["timezone"])).date()
        archive_report = request("/reports?" + urlencode({"start": end - timedelta(days=6), "end": end}))
        assert len(archive_report["daily"]) == 7 and archive_report["generatedMwh"] > 0
    meter = snapshot["telemetry"][0]["id"]
    assert request(f"/telemetry/{quote(meter, safe='')}/history")
    robot = next(robot["id"] for robot in snapshot["robots"] if robot["online"])
    robot_path = f"/robots/{quote(robot, safe='')}/commands/"

    def command(action):
        result = request(robot_path + action, "POST")
        assert result["status"] == "Confirmed", result

    with connect(socket_url, additional_headers={"Cookie": cookie}, origin=base, open_timeout=5) as stream:
        assert json.loads(stream.recv(timeout=5))["mqttOnline"]
        current = next(robot_view for robot_view in snapshot["robots"] if robot_view["id"] == robot)
        if current["status"] == "Emergency Stopped":
            command("reset")
        before = {entry["id"] for entry in snapshot["cleaningHistory"]}
        command("start")
        if current["supportsPause"]:
            command("pause")
            paused = wait_for(lambda view: any(r["id"] == robot and r["status"] == "Paused" for r in view["robots"]))
            paused_robot = next(r for r in paused["robots"] if r["id"] == robot)
            assert 0 < paused_robot["progressPct"] < 100
            sleep(2)
            # The mock would have left this sector by now if the edge were still running.
            waiting = next(r for r in request("/dashboard")["robots"] if r["id"] == robot)
            assert (waiting["status"], waiting["section"]) == ("Paused", paused_robot["section"])
            request(robot_path + "start", "POST", expected=409)
            command("resume")
        updated = wait_for(lambda view: any(entry["id"] not in before for entry in view["cleaningHistory"]), timeout=90)
        cycle = next(entry for entry in updated["cleaningHistory"] if entry["id"] not in before)
        assert cycle["sectorsCleaned"] > 0
        assert any(row["success"] for row in updated["sectorResults"])
        command("stop")
        halted = wait_for(lambda view: any(alert["device"] == robot and alert["type"] == "Emergency Stop"
                                           and alert["status"] == "New" for alert in view["alerts"]))
        alert = next(a for a in halted["alerts"] if a["device"] == robot and a["type"] == "Emergency Stop" and a["status"] == "New")
        alert_path = f"/alerts/{quote(alert['id'], safe='')}"
        request(alert_path + "?status=Acknowledged", "PATCH")
        request(alert_path + "?status=Resolved", "PATCH")
        command("reset")
        deadline = monotonic() + 10
        while monotonic() < deadline:
            message = json.loads(stream.recv(timeout=max(1, deadline - monotonic())))
            if any(a["id"] == alert["id"] and a["status"] == "Resolved" for a in message["alerts"]):
                break
        else:
            raise AssertionError("Resolved alert did not arrive over the WebSocket")

    today = date.today()
    report = request("/reports?" + urlencode({"start": today - timedelta(days=7), "end": today + timedelta(days=1)}))
    assert any(entry["id"] == cycle["id"] for entry in report["cycles"])
    if not recording:
        assert report["daily"]
    settings = request("/dashboard")["settings"]
    changed = {**settings, "refreshIntervalSec": 4 if settings["refreshIntervalSec"] != 4 else 5}
    request("/settings", "PUT", changed)
    assert request("/dashboard")["settings"] == changed
    request("/settings", "PUT", settings)
    request("/auth/logout", "POST", expected=204)
    request("/auth/session", expected=401)
    print("Passed: login, MQTT cleaning controls, WebSocket, alerts, reports, settings, logout")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8080")
    run(parser.parse_args().url.rstrip("/"))
