import asyncio
import json
import secrets
from collections import deque
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime, timedelta
from pathlib import Path
from time import monotonic
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, demo
from .dashboard import aggregate, cleaning_history, iso, preferences, robot_view, snapshot, telemetry_view
from .mqtt_bridge import MqttBridge
from .store import Store, now_ms
from .weather import forecasts

COOKIE = "solar_sweeper_session"
USER = {
    "email": config.EMAIL,
    "name": "Shrestha Bhowmick" if config.DEMO else "Solar Sweeper Operator",
    "role": "Operations Lead",
    "avatarUrl": "/profile/operator.png" if config.DEMO else None,
}


async def refresh_weather(app):
    while True:
        app.state.weather = await asyncio.to_thread(forecasts, app.state.weather)
        await asyncio.sleep(900)


async def run_demo(store):
    while True:
        interval = demo.STEP * 1000
        ts = now_ms() // interval * interval
        demo.sample(store, ts)
        await asyncio.sleep(max(0.2, (ts + interval - now_ms()) / 1000))


@asynccontextmanager
async def lifespan(app):
    store = app.state.store = Store()
    bridge = app.state.bridge = MqttBridge(store)
    app.state.failed_logins = deque()
    tasks = []
    try:
        app.state.weather = []
        app.state.soiling_study = None
        if config.RECORDING:
            demo.seed_recording(store)
            app.state.weather = demo.recorded_weather(store)
            if study_file := config.RECORDING.get("soilingStudy"):
                app.state.soiling_study = json.loads((config.ROOT / "datasets" / study_file).read_text())
        else:
            app.state.weather = config.REGISTRY.get("weather", []) if config.DEMO and not config.WEATHER_KEY else []
            tasks.append(asyncio.create_task(refresh_weather(app)))
            if config.DEMO:
                demo.seed(store, now_ms())
                tasks.append(asyncio.create_task(run_demo(store)))
        bridge.start()
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        bridge.close()
        store.db.close()


app = FastAPI(title="Solar Sweeper", lifespan=lifespan)
api = APIRouter(prefix="/api")


def authorized(request: Request):
    if not request.app.state.store.authorized(request.cookies.get(COOKIE)):
        raise HTTPException(401, "Sign in to continue")


def valid_origin(connection):
    origin = connection.headers.get("origin")
    if not origin:
        return True
    expected = config.ORIGIN or f"{connection.url.scheme.replace('ws', 'http')}://{connection.headers.get('host')}"
    return origin == expected


def same_origin(request: Request):
    if not valid_origin(request):
        raise HTTPException(403, "Request origin does not match dashboard")


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=1024)
    remember: bool = False


class Notifications(BaseModel):
    powerLoss: bool
    deviceOffline: bool
    cleaning: bool
    emergency: bool


class Preferences(BaseModel):
    refreshIntervalSec: int = Field(ge=1, le=60)
    timezone: str = Field(max_length=80)
    notifications: Notifications


@api.get("/health")
async def health(request: Request):
    return {"status": "ok", "mqttOnline": request.app.state.bridge.ready.is_set(), "mode": "demo" if config.DEMO else "live"}


@api.post("/auth/login", dependencies=[Depends(same_origin)])
async def login(data: Login, request: Request, response: Response):
    failures = request.app.state.failed_logins
    now = monotonic()
    while failures and failures[0] < now - 60:
        failures.popleft()
    if len(failures) >= 10:
        raise HTTPException(429, "Too many failed sign-in attempts. Try again in a minute.")
    email_ok = secrets.compare_digest(data.email.strip().lower().encode(), config.EMAIL.encode())
    password_ok = secrets.compare_digest(data.password.encode(), config.PASSWORD.encode())
    if not (email_ok and password_ok):
        failures.append(now)
        raise HTTPException(401, "Email or password is incorrect")
    store = request.app.state.store
    store.logout(request.cookies.get(COOKIE))
    token, ttl = store.session(data.remember)
    response.set_cookie(COOKIE, token, max_age=ttl if data.remember else None,
                        secure=config.SECURE_COOKIE, httponly=True, samesite="strict")
    return USER


@api.get("/auth/session", dependencies=[Depends(authorized)])
async def session():
    return USER


@api.post("/auth/logout", status_code=204, dependencies=[Depends(same_origin)])
async def logout(request: Request, response: Response):
    request.app.state.store.logout(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, secure=config.SECURE_COOKIE, httponly=True, samesite="strict")


def current_snapshot(state):
    with state.store.lock:
        return {**snapshot(state.store, state.bridge.ready.is_set(), state.weather),
                "soilingStudy": state.soiling_study}


@api.get("/dashboard", dependencies=[Depends(authorized)])
def dashboard(request: Request):
    return current_snapshot(request.app.state)


@api.get("/telemetry/{meter_id}/history", dependencies=[Depends(authorized)])
async def telemetry_history(meter_id: str, request: Request):
    meter = config.METERS.get(meter_id)
    if not meter:
        raise HTTPException(404, "Meter not found")
    store = request.app.state.store
    end = now_ms()
    if meter.get("recorded"):
        latest = store.latest(meter_id, "power")
        if latest is None:
            return []
        end = latest["ts"]
    rows = store.query(
        "SELECT * FROM events WHERE kind='power' AND device=? AND ts BETWEEN ? AND ? ORDER BY ts DESC LIMIT 3600",
        (meter_id, end - 3600_000, end),
    )
    return [{**telemetry_view(row, meter), "time": iso(row["ts"])} for row in reversed(rows)]


@api.get("/generation", dependencies=[Depends(authorized)])
def generation(request: Request, days: Literal["1", "7", "30"] = "1", siteId: str | None = None):
    if siteId and siteId not in config.SITES:
        raise HTTPException(404, "Site not found")
    store = request.app.state.store
    zone = ZoneInfo(preferences(store)["timezone"])
    end = (datetime.fromisoformat(config.RECORDING["end"]).astimezone(zone) if config.RECORDING else datetime.now(zone)).date()
    points, _, _ = aggregate(store, end - timedelta(days=int(days) - 1), end, zone, siteId, hourly=days == "1")
    return [{"time": p["label"], "actualPower": p["generated"], "expectedPower": p["expected"], "lossPct": p["lossPct"]}
            for p in points]


@api.get("/reports", dependencies=[Depends(authorized)])
def report(request: Request, start: date, end: date):
    if start > end or (end - start).days > 365 or start.year < 1970 or end.year > 9998:
        raise HTTPException(422, "Choose a valid date range of up to 366 days")
    store = request.app.state.store
    points, lo, hi = aggregate(store, start, end, ZoneInfo(preferences(store)["timezone"]))
    cycles = cleaning_history(store, lo, hi, limit=-1)
    generated = sum(p["generated"] for p in points)
    expected = sum(p["expected"] for p in points)
    return {"daily": points, "cycles": cycles, "generatedMwh": round(generated, 3) if points else None,
            "expectedMwh": round(expected, 3) if points else None,
            "efficiencyPct": round(100 * generated / expected, 1) if expected else None,
            "lostMwh": round(sum(p["lost"] for p in points), 3) if points else None}


@api.patch("/alerts/{alert_id}", dependencies=[Depends(authorized), Depends(same_origin)])
async def update_alert(alert_id: str, request: Request, status: Literal["Acknowledged", "Resolved"]):
    store = request.app.state.store
    with store.transaction() as db:
        row = db.execute("SELECT * FROM alerts WHERE id=?", (alert_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Alert not found")
        if row["status"] == "Resolved" and status != row["status"]:
            raise HTTPException(409, "The alert is already resolved")
        if row["status"] != status:
            db.execute("UPDATE alerts SET status=? WHERE id=?", (status, alert_id))
            store.activity(db, f"{row['type']} alert {status.lower()} for {row['device']}",
                           "success" if status == "Resolved" else "info")
    return {"status": status}


@api.put("/settings", dependencies=[Depends(authorized), Depends(same_origin)])
async def save_settings(data: Preferences, request: Request):
    try:
        ZoneInfo(data.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "Use a valid IANA timezone such as Asia/Kolkata") from None
    store = request.app.state.store
    settings = data.model_dump()
    with store.transaction() as db:
        db.execute("INSERT INTO preferences VALUES (1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                   (json.dumps(settings),))
        store.activity(db, "Dashboard preferences saved", "success")
    return settings


@api.post("/robots/{robot_id}/commands/{action}", dependencies=[Depends(authorized), Depends(same_origin)])
async def robot_command(robot_id: str, action: Literal["start", "pause", "resume", "stop", "reset"], request: Request):
    store = request.app.state.store
    bridge = request.app.state.bridge
    robot = config.ROBOTS.get(robot_id)
    if not robot:
        raise HTTPException(404, "Robot not found")
    command_id = str(uuid4())
    run_context = {}
    with store.transaction() as db:
        view = robot_view(store, robot, bridge.ready.is_set())
        if not bridge.ready.is_set() or (action != "stop" and not view["online"]):
            raise HTTPException(503, "Robot connection is unavailable. Use the local stop for an emergency.")
        allowed = {"start": "Idle", "pause": "Cleaning", "resume": "Paused", "reset": "Emergency Stopped"}
        if action in allowed and view["status"] != allowed[action]:
            raise HTTPException(409, f"Robot state does not allow {action}")
        if action == "reset" and view["edgeState"] != "Error":
            raise HTTPException(409, "This fault requires on-site service")
        if action in {"pause", "resume"}:
            if not view["supportsPause"]:
                raise HTTPException(409, "This robot does not support sector pause and resume")
            if action == "pause" and not view["canPause"]:
                raise HTTPException(409, "The robot is finishing the last sector")
            payload = json.loads(store.latest(robot_id, "status")["payload"])
            run_context["run_id"] = payload.get("run_id")
            if action == "resume":
                run_context["pause_id"] = payload.get("command_id")
            if not all(isinstance(value, str) and value for value in run_context.values()):
                raise HTTPException(409, "The edge has not reported the current cleaning run")
        pending = db.execute("SELECT action FROM commands WHERE robot=? AND status='Pending' ORDER BY ts DESC",
                             (robot_id,)).fetchall()
        if pending and (action != "stop" or any(row["action"] == "stop" for row in pending)):
            raise HTTPException(409, "A robot command is still awaiting confirmation")
        if action == "stop":
            db.execute("UPDATE commands SET status='Unconfirmed' WHERE robot=? AND status='Pending'", (robot_id,))
        db.execute("INSERT INTO commands VALUES (?,?,?,?,'Pending')", (command_id, robot_id, action, now_ms()))
        store.activity(db, f"{action.capitalize()} requested for {robot['name']}")
    result = await asyncio.to_thread(bridge.dispatch, robot, action, command_id, run_context)
    timeout = 25 if action == "pause" else 8
    deadline = monotonic() + (timeout if result else 1)
    while monotonic() < deadline:
        status = store.query("SELECT status FROM commands WHERE id=?", (command_id,))[0]["status"]
        if status != "Pending":
            return {"id": command_id, "status": status}
        await asyncio.sleep(0.1)
    with store.transaction() as db:
        update = db.execute("UPDATE commands SET status='Unconfirmed' WHERE id=? AND status='Pending'", (command_id,))
        if update.rowcount:
            store.activity(db, f"No edge confirmation for {robot['name']} {action}", "warning")
    status = store.query("SELECT status FROM commands WHERE id=?", (command_id,))[0]["status"]
    return {"id": command_id, "status": status}


@app.websocket("/ws/telemetry")
async def stream(websocket: WebSocket):
    state = websocket.app.state
    token = websocket.cookies.get(COOKIE)
    if not valid_origin(websocket) or not state.store.authorized(token):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    previous = None
    try:
        while state.store.authorized(token):
            view = await asyncio.to_thread(current_snapshot, state)
            if view != previous:
                await websocket.send_json(view)
                previous = view
            try:
                event = await asyncio.wait_for(websocket.receive(), 1)
                if event["type"] == "websocket.disconnect":
                    return
            except TimeoutError:
                pass
        await websocket.close(code=1008)
    except (WebSocketDisconnect, RuntimeError):
        return


app.include_router(api)
build = Path(__file__).resolve().parents[1] / "dist"
if build.is_dir():
    app.mount("/", StaticFiles(directory=build, html=True), name="dashboard")
