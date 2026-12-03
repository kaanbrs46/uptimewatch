import asyncio
import ipaddress
import os
import socket
import sqlite3
import time
from contextlib import asynccontextmanager, closing, suppress
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, HttpUrl

@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(run_scheduler())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="UptimeWatch", version="0.2.0", lifespan=lifespan)
active_checks = set()

STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")

class MonitorInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    url: HttpUrl


def db():
    conn = sqlite3.connect(os.environ.get("UPTIME_DB", "uptime.db"))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS monitors (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS checks (
            id INTEGER PRIMARY KEY, monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
            checked_at TEXT NOT NULL, status TEXT NOT NULL, status_code INTEGER,
            latency_ms INTEGER NOT NULL, error TEXT
        );
        CREATE INDEX IF NOT EXISTS checks_monitor ON checks(monitor_id, id);
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY, monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
            status TEXT NOT NULL, created_at TEXT NOT NULL, acknowledged INTEGER NOT NULL DEFAULT 0
        );
    """)
    return conn

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")

@app.get("/api/monitors")
def monitors():
    with closing(db()) as conn:
        return [dict(r) for r in conn.execute("""
            SELECT m.*, c.status, c.status_code, c.latency_ms, c.checked_at,
              (SELECT ROUND(100.0 * AVG(CASE WHEN status='up' THEN 1 ELSE 0 END),1)
               FROM checks WHERE monitor_id=m.id) AS uptime_percent
            FROM monitors m LEFT JOIN checks c ON c.id=(SELECT MAX(id) FROM checks WHERE monitor_id=m.id)
            ORDER BY m.id DESC
        """)]

@app.post("/api/monitors", status_code=201)
def create_monitor(body: MonitorInput):
    url = str(body.url)
    parsed = urlsplit(url)
    if parsed.username is not None or parsed.password is not None or parsed.port not in (None, 443 if parsed.scheme == "https" else 80):
        raise HTTPException(400, "Use an HTTP(S) URL without credentials or a custom port.")
    if not body.name.strip():
        raise HTTPException(400, "Name cannot be blank.")
    with closing(db()) as conn, conn:
        try:
            cursor = conn.execute("INSERT INTO monitors(name,url) VALUES (?,?)", (body.name.strip(), url))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "URL already exists.")
        return {"id": cursor.lastrowid, "name": body.name.strip(), "url": url}


def get_monitor(conn, monitor_id):
    row = conn.execute("SELECT * FROM monitors WHERE id=?", (monitor_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Monitor not found.")
    return row

@app.delete("/api/monitors/{monitor_id}")
def delete_monitor(monitor_id: int):
    with closing(db()) as conn, conn:
        get_monitor(conn, monitor_id)
        conn.execute("DELETE FROM monitors WHERE id=?", (monitor_id,))
    return {"deleted": True}

@app.get("/api/monitors/{monitor_id}/checks")
def history(monitor_id: int):
    with closing(db()) as conn:
        get_monitor(conn, monitor_id)
        return [dict(r) for r in conn.execute("SELECT * FROM checks WHERE monitor_id=? ORDER BY id DESC LIMIT 100", (monitor_id,))]

async def ensure_public_url(url: str):
    parsed = urlsplit(url)
    port = 443 if parsed.scheme == "https" else 80
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.port not in (None, port):
        raise ValueError("Invalid HTTP(S) destination")
    addresses = await asyncio.wait_for(
        asyncio.to_thread(socket.getaddrinfo, parsed.hostname, port, type=socket.SOCK_STREAM), timeout=5
    )
    ips = [ipaddress.ip_address(address[4][0]) for address in addresses]
    if not ips or any(not ip.is_global or ip.is_multicast or ip.is_reserved
                      or (isinstance(ip, ipaddress.IPv6Address)
                          and (ip.ipv4_mapped or ip.sixtofour or ip.teredo or ip in ipaddress.ip_network("64:ff9b::/96")))
                      for ip in ips):
        raise ValueError("Only public IP addresses are allowed")
    return str(ips[0])


async def probe(url: str):
    start = time.monotonic()
    status, code, error = "down", None, None
    try:
        address = await ensure_public_url(url)
        original = httpx.URL(url)
        target = original.copy_with(host=address)
        host = original.raw_host.decode("ascii")
        authority = f"[{host}]" if ":" in host else host
        async with httpx.AsyncClient(timeout=5, follow_redirects=False, trust_env=False) as client:
            async with client.stream("GET", target, headers={"Host": authority},
                                     extensions={"sni_hostname": host}) as response:
                code = response.status_code
                status = "up" if 200 <= code < 400 else "down"
    except (httpx.HTTPError, OSError, ValueError, TimeoutError) as exc:
        error = str(exc)[:300] or type(exc).__name__
    return {"status": status, "status_code": code, "latency_ms": round((time.monotonic()-start)*1000), "error": error}


@app.post("/api/monitors/{monitor_id}/check")
async def check(monitor_id: int):
    if monitor_id in active_checks:
        raise HTTPException(409, "A check is already running.")
    active_checks.add(monitor_id)
    try:
        with closing(db()) as conn:
            monitor = get_monitor(conn, monitor_id)
        result = await probe(monitor["url"])
        checked_at = datetime.now(timezone.utc).isoformat()
        with closing(db()) as conn, conn:
            get_monitor(conn, monitor_id)
            previous = conn.execute(
                "SELECT status FROM checks WHERE monitor_id=? ORDER BY id DESC LIMIT 1", (monitor_id,)
            ).fetchone()
            cur = conn.execute("INSERT INTO checks(monitor_id,checked_at,status,status_code,latency_ms,error) VALUES (?,?,?,?,?,?)", (monitor_id, checked_at, result["status"], result["status_code"], result["latency_ms"], result["error"]))
            if result["status"] != (previous["status"] if previous else "up"):
                conn.execute("INSERT INTO notifications(monitor_id,status,created_at) VALUES (?,?,?)",
                             (monitor_id, result["status"], checked_at))
            return {"id": cur.lastrowid, "monitor_id": monitor_id, "checked_at": checked_at, **result}
    finally:
        active_checks.discard(monitor_id)


async def check_due_monitors(interval):
    cutoff = datetime.fromtimestamp(time.time() - interval, timezone.utc).isoformat()
    with closing(db()) as conn:
        due = conn.execute("""
            SELECT m.id FROM monitors m WHERE COALESCE(
                (SELECT checked_at FROM checks WHERE monitor_id=m.id ORDER BY id DESC LIMIT 1), ''
            ) < ? ORDER BY m.id
        """, (cutoff,)).fetchall()
    for monitor in due:
        with suppress(HTTPException):
            await check(monitor["id"])


async def run_scheduler():
    interval = max(30, int(os.environ.get("UPTIME_INTERVAL_SECONDS", "300")))
    while True:
        await asyncio.sleep(min(interval, 30))
        await check_due_monitors(interval)


@app.get("/api/notifications")
def notifications():
    with closing(db()) as conn:
        rows = conn.execute("""
            SELECT n.*, m.name FROM notifications n JOIN monitors m ON m.id=n.monitor_id
            WHERE n.acknowledged=0 ORDER BY n.id DESC LIMIT 100
        """)
        return [dict(row) for row in rows]


@app.post("/api/notifications/{notification_id}/acknowledge")
def acknowledge(notification_id: int):
    with closing(db()) as conn, conn:
        if not conn.execute("UPDATE notifications SET acknowledged=1 WHERE id=?", (notification_id,)).rowcount:
            raise HTTPException(404, "Notification not found.")
    return {"acknowledged": True}
