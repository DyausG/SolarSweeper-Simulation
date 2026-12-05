import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEMO = os.getenv("SOLAR_MODE", "demo") == "demo"
if os.getenv("SOLAR_MODE", "demo") not in {"demo", "live"}:
    raise ValueError("SOLAR_MODE must be demo or live")
REGISTRY = json.loads(Path(os.getenv("SOLAR_REGISTRY", ROOT / ("demo.json" if DEMO else "registry.json"))).read_text())
DATABASE = Path(os.getenv("SOLAR_DB", ROOT / "data" / ("demo.sqlite3" if DEMO else "live.sqlite3")))
MQTT_HOST = os.getenv("SOLAR_MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("SOLAR_MQTT_PORT", "1883"))
WEATHER_KEY = os.getenv("SOLAR_WEATHER_API_KEY", "")
EMAIL = os.getenv("SOLAR_ADMIN_EMAIL", "admin@solarsweeper.com").lower()
PASSWORD = os.getenv("SOLAR_ADMIN_PASSWORD", "admin123" if DEMO else "")
SECURE_COOKIE = os.getenv("SOLAR_SECURE_COOKIE", "0" if DEMO else "1") == "1"
ORIGIN = os.getenv("SOLAR_ORIGIN")
if not DEMO and (len(PASSWORD) < 12 or PASSWORD == "admin123"):
    raise ValueError("Live mode requires SOLAR_ADMIN_PASSWORD with at least 12 characters")

SITES = {site["id"]: site for site in REGISTRY["sites"]}
ROBOTS = {robot["id"]: robot for robot in REGISTRY["robots"]}
METERS = {meter["id"]: meter for meter in REGISTRY.get("meters", [])}
RECORDING = REGISTRY.get("recording") if DEMO else None
TOPICS = {}
for entries, kinds in (
    (ROBOTS, ("status", "alert", "cycle_summary", "health", "detections", "clean_result", "maintenance")),
    (METERS, ("power",)),
):
    for entry in entries.values():
        if entry["siteId"] not in SITES:
            raise ValueError(f"Unknown site for {entry['id']}")
        prefix = entry["topicPrefix"].strip("/")
        if not prefix or any(char in prefix for char in ("+", "#", "\x00")):
            raise ValueError(f"Invalid MQTT topic prefix for {entry['id']}")
        entry["topicPrefix"] = prefix
        for kind in kinds:
            suffix = entry.get("telemetryTopics", {}).get(kind, f"telemetry/{kind}")
            topic = f"{prefix}/{suffix.lstrip('/')}"
            if topic in TOPICS:
                raise ValueError(f"Duplicate MQTT topic {topic}")
            TOPICS[topic] = (entry, kind)

COMMANDS = {
    "start": ("cmd/start_clean", 1),
    "pause": ("cmd/pause", 1),
    "resume": ("cmd/resume", 1),
    "stop": ("cmd/abort", 2),
    "reset": ("cmd/reset", 1),
}
CLEANING_STATES = {"Inspection", "DryClean", "WetClean", "Sweeping"}

if RECORDING:
    for meter in RECORDING["meters"]:
        if meter["siteId"] not in SITES or meter["id"] in METERS:
            raise ValueError(f"Invalid archive meter {meter['id']}")
        METERS[meter["id"]] = {**meter, "recorded": True}
elif DEMO:
    METERS.update({
        f"DEMO-METER-{site['id'].upper()}": {"id": f"DEMO-METER-{site['id'].upper()}", "siteId": site["id"]}
        for site in SITES.values()
    })
