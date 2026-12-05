import hashlib
import json
import secrets
import sqlite3
from contextlib import contextmanager
from threading import RLock
from time import time

from . import config


def now_ms():
    return int(time() * 1000)


class Store:
    def __init__(self):
        config.DATABASE.parent.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.db = sqlite3.connect(config.DATABASE, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY, device TEXT NOT NULL, kind TEXT NOT NULL,
                ts INTEGER NOT NULL, received INTEGER NOT NULL, payload TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS event_lookup ON events(kind, device, ts DESC);
            CREATE INDEX IF NOT EXISTS event_time ON events(kind, ts DESC);
            CREATE TABLE IF NOT EXISTS alerts (
                id TEXT PRIMARY KEY, device TEXT NOT NULL, site TEXT NOT NULL, ts INTEGER NOT NULL,
                type TEXT NOT NULL, message TEXT NOT NULL, severity TEXT NOT NULL, status TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS commands (
                id TEXT PRIMARY KEY, robot TEXT NOT NULL, action TEXT NOT NULL, ts INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS robot_commands ON commands(robot, ts DESC);
            CREATE TABLE IF NOT EXISTS activity (
                id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, message TEXT NOT NULL, tone TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS preferences (id INTEGER PRIMARY KEY CHECK(id = 1), payload TEXT NOT NULL);
        """)
        with self.transaction() as db:
            db.execute("UPDATE commands SET status='Unconfirmed' WHERE status='Pending'")

    @contextmanager
    def transaction(self):
        with self.lock, self.db:
            yield self.db

    def query(self, sql, params=()):
        with self.lock:
            return self.db.execute(sql, params).fetchall()

    def session(self, remember):
        token = secrets.token_urlsafe(32)
        ttl = 7 * 86400 if remember else 12 * 3600
        with self.transaction() as db:
            db.execute("DELETE FROM sessions WHERE expires <= ?", (now_ms(),))
            db.execute("INSERT INTO sessions VALUES (?, ?)", (self.hash_token(token), now_ms() + ttl * 1000))
        return token, ttl

    @staticmethod
    def hash_token(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def authorized(self, token):
        return bool(token and self.query("SELECT 1 FROM sessions WHERE token=? AND expires>?",
                                         (self.hash_token(token), now_ms())))

    def logout(self, token):
        if token:
            with self.transaction() as db:
                db.execute("DELETE FROM sessions WHERE token=?", (self.hash_token(token),))

    @staticmethod
    def activity(db, message, tone="info", ts=None):
        db.execute("INSERT INTO activity(ts,message,tone) VALUES (?,?,?)", (ts or now_ms(), message, tone))

    def ingest(self, entry, kind, payload):
        ts = payload["timestamp_ms"]
        if kind == "maintenance":
            encoded = json.dumps(payload, allow_nan=False)
            with self.transaction() as db:
                db.execute(
                    "INSERT INTO events VALUES (?,?,?,?,?,?) "
                    "ON CONFLICT(id) DO UPDATE SET ts=excluded.ts, received=excluded.received, payload=excluded.payload",
                    (f"{entry['id']}:maintenance:latest", entry["id"], kind, ts, now_ms(), encoded),
                )
            return
        message_id = payload.get("message_id")
        if not message_id:
            message_id = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        event_id = f"{entry['id']}:{kind}:{message_id}"
        with self.transaction() as db:
            inserted = db.execute("INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?)",
                                  (event_id, entry["id"], kind, ts, now_ms(), json.dumps(payload, allow_nan=False)))
            if not inserted.rowcount:
                return
            if kind == "status":
                self.confirm_command(db, entry, payload, ts)
            if kind == "alert":
                code = payload.get("alert_type", payload.get("fault_code", "EDGE_ALERT"))
                alert_type = "Emergency Stop" if code in {"ESTOP_TRIGGERED", "EMERGENCY_STOP"} else "Robot Fault"
                severity = str(payload.get("severity", "HIGH")).capitalize()
                severity = severity if severity in {"Low", "Medium", "High", "Critical"} else "High"
                self.add_alert(db, event_id, entry, ts, alert_type, str(payload.get("reason", code)), severity)
            if kind == "cycle_summary":
                self.activity(db, f"{entry['name']} completed an edge cleaning cycle", "success", ts)
            if kind == "power":
                latest = db.execute("SELECT MAX(ts) FROM events WHERE device=? AND kind='power'", (entry["id"],)).fetchone()[0]
                loss = power_loss(payload["expectedPowerKw"], payload["powerKw"])
                if ts == latest and loss >= 18:
                    self.add_alert(db, event_id, entry, ts, "Power Loss Detected",
                                   f"{entry['id']} is {loss:.1f}% below expected output.",
                                   "Critical" if loss >= 24 else "High", deduplicate=True)

    def add_alert(self, db, event_id, entry, ts, alert_type, message, severity, deduplicate=False):
        if deduplicate and db.execute(
            "SELECT 1 FROM alerts WHERE device=? AND type=? AND status!='Resolved'", (entry["id"], alert_type)
        ).fetchone():
            return
        db.execute("INSERT INTO alerts VALUES (?,?,?,?,?,?,?,'New')",
                   (event_id, entry["id"], entry["siteId"], ts, alert_type, message, severity))
        self.activity(db, f"{entry['id']} · {message}", "critical" if severity == "Critical" else "warning", ts)

    def confirm_command(self, db, entry, payload, ts):
        command_id = payload.get("command_id")
        row = db.execute("SELECT * FROM commands WHERE id=? AND robot=? AND status IN ('Pending','Unconfirmed')",
                         (str(command_id), entry["id"])).fetchone()
        if row is None:
            return
        state = payload.get("state")
        action = row["action"]
        latched = payload.get("estop_latched")
        success = (
            action == "start" and state in config.CLEANING_STATES and payload.get("run_id") == row["id"]
            or action == "pause" and state == "Paused" and latched is False
            or action == "resume" and state == "Inspection" and latched is False
            or action == "stop" and latched is True and state in {"Error", "Hardware_Fault"}
            or action == "reset" and latched is False and state == "Idle"
        )
        if success:
            db.execute("UPDATE commands SET status='Confirmed' WHERE id=?", (row["id"],))
            self.activity(db, f"{entry['name']} confirmed {action}", "critical" if action == "stop" else "success", ts)

    def latest(self, device, kind, at=None):
        rows = self.query(
            "SELECT * FROM events WHERE device=? AND kind=? AND ts<=? ORDER BY ts DESC,rowid DESC LIMIT 1",
            (device, kind, at if at is not None else now_ms() + 5000),
        )
        return rows[0] if rows else None


def power_loss(expected, actual):
    return round(max(0, 100 * (expected - actual) / expected), 1) if expected > 0 else 0
