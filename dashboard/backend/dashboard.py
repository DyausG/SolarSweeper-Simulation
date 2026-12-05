import json
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from . import config
from .store import now_ms, power_loss


def iso(timestamp):
    return datetime.fromtimestamp(timestamp / 1000, timezone.utc).isoformat()


def is_fresh(row, seconds):
    return row is not None and now_ms() - row["ts"] < seconds * 1000


def robot_view(store, entry, broker_online):
    row = store.latest(entry["id"], "status")
    payload = json.loads(row["payload"]) if row else {}
    state = payload.get("state")
    online = broker_online and is_fresh(row, 16) and payload.get("network_status") != "offline"
    if payload.get("estop_latched"):
        status = "Emergency Stopped"
    elif not online:
        status = "Offline"
    elif state in config.CLEANING_STATES:
        status = "Cleaning"
    elif state == "Paused":
        status = "Paused"
    else:
        status = "Idle" if state == "Idle" else "Maintenance"
    sector = payload.get("current_sector")
    total = payload.get("total_sectors")
    in_sector = type(sector) is int and sector >= 0
    supports_pause = payload.get("pause_at_sector_boundary") is True
    has_next_sector = in_sector and type(total) is int and sector + 1 < total
    progress = None
    if status in {"Cleaning", "Paused"} and in_sector and type(total) is int and total > 0:
        progress = min(100, round(100 * sector / total))
    cycle = store.latest(entry["id"], "cycle_summary")
    if status == "Idle" and cycle and cycle["ts"] <= row["ts"]:
        progress = 100
    command_rows = store.query("SELECT * FROM commands WHERE robot=? ORDER BY ts DESC,rowid DESC LIMIT 1", (entry["id"],))
    command = dict(command_rows[0]) if command_rows else None
    health = store.latest(entry["id"], "health")
    diagnostics = json.loads(health["payload"]) if health else {}
    maint_row = store.latest(entry["id"], "maintenance")
    maint = json.loads(maint_row["payload"]) if maint_row else {}
    res_ml = maint.get("reservoir_ml")
    cap_ml = maint.get("reservoir_capacity_ml")
    tank_pct = round(100 * res_ml / cap_ml, 1) if type(res_ml) in (int, float) and type(cap_ml) in (int, float) and cap_ml > 0 else None
    return {
        "id": entry["id"], "name": entry["name"], "currentSiteId": entry["siteId"],
        "currentSite": config.SITES[entry["siteId"]]["name"], "status": status, "online": online,
        "supportsPause": supports_pause, "canPause": supports_pause and status == "Cleaning" and has_next_sector,
        "edgeState": state, "lastSeen": iso(row["ts"]) if row else None, "lastCommand": command,
        "batteryPct": None, "waterTankPct": tank_pct, "progressPct": progress,
        "sweptAreaPct": maint.get("swept_area_pct"),
        "modelCleanlinessPct": maint.get("model_cleanliness_pct"),
        "reservoirMl": res_ml,
        "waterUsedMl": maint.get("water_used_ml"),
        "section": f"Sector {sector + 1}" if in_sector else "—",
        "cpuTempC": diagnostics.get("cpu_temp_c"), "uptimeSec": payload.get("uptime_sec"),
    }


def telemetry_view(row, meter):
    payload = json.loads(row["payload"])
    loss = power_loss(payload["expectedPowerKw"], payload["powerKw"])
    return {
        **{key: payload[key] for key in ("powerKw", "expectedPowerKw", "voltage", "current", "panelTempC",
                                         "ambientTempC", "irradianceWm2")},
        "id": row["device"], "timestamp": iso(row["ts"]), "siteId": meter["siteId"],
        "site": config.SITES[meter["siteId"]]["name"], "device": row["device"],
        "efficiencyPct": round(100 * payload["powerKw"] / payload["expectedPowerKw"], 1) if payload["expectedPowerKw"] > 0 else None,
        "powerLossPct": loss if payload["expectedPowerKw"] > 0 else None,
        "status": "Offline" if not meter.get("recorded") and not is_fresh(row, max(60, payload["interval_seconds"] * 3)) else
        "Critical" if loss >= 24 else "Warning" if loss >= 18 else "Normal",
    }


def cleaning_history(store, lower=0, upper=None, limit=200):
    rows = store.query(
        "SELECT * FROM events WHERE kind='cycle_summary' AND ts>=? AND ts<? ORDER BY ts DESC LIMIT ?",
        (lower, upper or now_ms() + 5000, limit),
    )
    history = []
    for row in rows:
        robot = config.ROBOTS.get(row["device"])
        if robot:
            payload = json.loads(row["payload"])
            duration = payload.get("total_duration_s")
            history.append({
                "id": row["id"], "date": iso(row["ts"]), "site": config.SITES[robot["siteId"]]["name"],
                "robot": robot["name"], "duration": f"{round(duration, 1)} s" if type(duration) in (int, float) else "—",
                "sectorsCleaned": payload.get("total_sectors_cleaned"), "pumpUptimeSec": payload.get("water_pump_uptime_s"),
                "status": "Completed",
            })
    return history


def recent_sector_results(store):
    rows = store.query("SELECT * FROM events WHERE kind='clean_result' ORDER BY ts DESC,rowid DESC LIMIT 30")
    results = []
    for row in rows:
        robot = config.ROBOTS.get(row["device"])
        if robot:
            payload = json.loads(row["payload"])
            sector = payload.get("sector_id")
            results.append({
                "id": row["id"], "timestamp": iso(row["ts"]), "robot": robot["name"],
                "sector": sector + 1 if type(sector) is int and sector >= 0 else None,
                "debris": payload.get("debris_type") if payload.get("debris_detected") else None,
                "action": payload.get("action_taken"), "durationMs": payload.get("duration_ms"),
                "success": payload.get("success"),
            })
    return results

def default_preferences():
    return {"refreshIntervalSec": 3, "timezone": "Asia/Kolkata", "notifications": {
        "powerLoss": True, "deviceOffline": True, "cleaning": True, "emergency": True,
    }}


def preferences(store):
    rows = store.query("SELECT payload FROM preferences WHERE id=1")
    return json.loads(rows[0]["payload"]) if rows else default_preferences()


def total(values):
    values = list(values)
    return round(sum(values), 4) if values else None


def snapshot(store, broker_online, weather):
    robots = [robot_view(store, entry, broker_online) for entry in config.ROBOTS.values()]
    telemetry = []
    devices = [{
        "id": robot["id"], "siteId": robot["currentSiteId"], "siteName": robot["currentSite"],
        "type": "Solar Sweeper Robot",
        "status": robot["status"] if robot["status"] in {"Cleaning", "Paused", "Emergency Stopped", "Offline"} else
        "Warning" if robot["status"] == "Maintenance" else "Online",
        "lastSeen": robot["lastSeen"], "batteryPct": None, "signalStrengthPct": None,
        "firmwareVersion": "—", "notes": f"Edge state: {robot['edgeState'] or 'Waiting for heartbeat'}",
    } for robot in robots]
    for meter in config.METERS.values():
        row = store.latest(meter["id"], "power")
        reading = telemetry_view(row, meter) if row else None
        if reading:
            telemetry.append(reading)
        devices.append({
            "id": meter["id"], "siteId": meter["siteId"], "siteName": config.SITES[meter["siteId"]]["name"],
            "type": "Energy Meter", "status": "Offline" if not reading or reading["status"] == "Offline" else
            "Recorded" if meter.get("recorded") else "Online" if reading["status"] == "Normal" else "Warning",
            "lastSeen": iso(row["ts"]) if row else None, "batteryPct": None, "signalStrengthPct": None,
            "firmwareVersion": "—", "notes": "NIST campus PV archive" if meter.get("recorded") else
            "Simulated solar meter" if config.DEMO and "topicPrefix" not in meter else "MQTT solar meter",
        })

    history = cleaning_history(store)
    sites = []
    for entry in config.SITES.values():
        site_id = entry["id"]
        site_devices = [device for device in devices if device["siteId"] == site_id]
        site_robots = [robot for robot in robots if robot["currentSiteId"] == site_id]
        robot = next((item for item in site_robots if item["status"] == "Cleaning"), None)
        robot = robot or next(iter(site_robots), None)
        readings = [reading for reading in telemetry if reading["siteId"] == site_id and reading["status"] != "Offline"]
        forecast = next((item for item in weather if item["siteId"] == site_id), {})
        actual = total(reading["powerKw"] / 1000 for reading in readings)
        expected = total(reading["expectedPowerKw"] / 1000 for reading in readings)
        loss = power_loss(expected, actual) if expected and actual is not None else None
        first = readings[0] if readings else {}
        last_cleaning = next((item["date"] for item in history if item["site"] == entry["name"]), None)
        online = sum(device["status"] not in {"Offline", "Recorded"} for device in site_devices)
        recorded = any(device["status"] == "Recorded" for device in site_devices)
        state = robot["status"] if robot else "No robot assigned"
        health = ("Offline" if not (online or recorded) else "Cleaning" if state == "Cleaning" else
                  "Power Loss" if loss is not None and loss >= 18 else
                  "Warning" if any(device["status"] in {"Warning", "Emergency Stopped"} for device in site_devices) else "Normal")
        sites.append({
            **entry, "onlineDevices": online, "totalDevices": len(site_devices), "recorded": recorded,
            "currentProductionMw": actual, "expectedProductionMw": expected, "powerLossPct": loss,
            "cleaningStatus": state, "weatherCondition": forecast.get("condition", "Unavailable"), "health": health,
            "ambientTempC": first.get("ambientTempC", forecast.get("temperatureC")), "panelTempC": first.get("panelTempC"),
            "humidityPct": forecast.get("humidityPct"), "irradianceWm2": first.get("irradianceWm2"),
            "windKph": forecast.get("windKph"), "lastCleaning": last_cleaning, "nextCleaning": "Unscheduled",
            "robotState": state, "waterTankPct": robot["waterTankPct"] if robot else None,
            "cleaningProgressPct": robot["progressPct"] if robot else None,
            "sweptAreaPct": robot["sweptAreaPct"] if robot else None,
            "modelCleanlinessPct": robot["modelCleanlinessPct"] if robot else None,
            "reservoirMl": robot["reservoirMl"] if robot else None,
            "waterUsedMl": robot["waterUsedMl"] if robot else None,
        })
    alerts = [{
        "id": row["id"], "timestamp": iso(row["ts"]), "siteId": row["site"], "site": config.SITES[row["site"]]["name"],
        "device": row["device"], "type": row["type"], "message": row["message"], "severity": row["severity"],
        "status": row["status"],
    } for row in store.query("SELECT * FROM alerts ORDER BY ts DESC") if row["site"] in config.SITES
        and (not config.RECORDING or row["device"] in config.ROBOTS or row["device"] in config.METERS)]
    actual = total(site["currentProductionMw"] for site in sites if site["currentProductionMw"] is not None)
    expected = total(site["expectedProductionMw"] for site in sites if site["expectedProductionMw"] is not None)
    return {
        "mode": "demo" if config.DEMO else "live", "mqttOnline": broker_online,
        "recording": {key: config.RECORDING[key] for key in ("name", "url", "start", "end")} if config.RECORDING else None,
        "sites": sites, "robots": robots, "devices": devices, "alerts": alerts, "weather": weather,
        "telemetry": telemetry, "cleaningHistory": history, "sectorResults": recent_sector_results(store),
        "settings": preferences(store),
        "connection": {"mqttHost": config.MQTT_HOST, "mqttPort": config.MQTT_PORT,
                       "weatherProvider": "NIST observations" if config.RECORDING else
                       "WeatherAPI" if config.WEATHER_KEY else "Demo forecast" if config.DEMO else "Unconfigured"},
        "activities": [{"id": str(row["id"]), "timestamp": iso(row["ts"]), "message": row["message"], "tone": row["tone"]}
                       for row in store.query("SELECT * FROM activity ORDER BY ts DESC,id DESC LIMIT 24")],
        "summary": {
            "totalSites": len(sites), "activeDevices": sum(site["onlineDevices"] for site in sites),
            "currentPowerMw": actual, "estimatedPowerLossPct": power_loss(expected, actual) if expected else None,
            "activeAlerts": sum(alert["status"] != "Resolved" for alert in alerts),
            "cleaningRobotsActive": sum(robot["status"] == "Cleaning" for robot in robots),
        },
    }


def aggregate(store, start, end, zone, site_id=None, hourly=False):
    lower = datetime.combine(start, time.min, zone)
    upper = datetime.combine(end + timedelta(days=1), time.min, zone)
    lo, hi = int(lower.timestamp() * 1000), int(upper.timestamp() * 1000)
    meters = {key for key, meter in config.METERS.items() if not site_id or meter["siteId"] == site_id}
    buckets = {}
    seen_until = {}
    for row in store.query("SELECT * FROM events WHERE kind='power' AND ts>? AND ts<=? ORDER BY ts",
                           (lo, hi + 3600_000)):
        if row["device"] not in meters:
            continue
        sample = json.loads(row["payload"])
        cursor = max(lo, row["ts"] - sample["interval_seconds"] * 1000, seen_until.get(row["device"], lo))
        end_ms = min(hi, row["ts"])
        seen_until[row["device"]] = end_ms
        while cursor < end_ms:
            dt = datetime.fromtimestamp(cursor / 1000, zone)
            if hourly:
                boundary = dt.replace(minute=0, second=0, microsecond=0).timestamp() + 3600
            else:
                boundary = datetime.combine(dt.date() + timedelta(days=1), time.min, zone).timestamp()
            segment_end = min(end_ms, int(boundary * 1000))
            hours = (segment_end - cursor) / 3600_000
            label = dt.strftime("%H:%M %z") if hourly else dt.date().isoformat()
            values = buckets.setdefault(label, [0, 0])
            values[0] += sample["powerKw"] * hours / 1000
            values[1] += sample["expectedPowerKw"] * hours / 1000
            cursor = segment_end
    points = [{"label": label, "generated": round(actual, 4), "expected": round(expected, 4),
               "lost": round(max(0, expected - actual), 4),
               "lossPct": power_loss(expected, actual) if expected else None}
              for label, (actual, expected) in buckets.items()]
    return points, lo, hi
