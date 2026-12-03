import asyncio
import ipaddress
import os
import socket
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, HttpUrl

app = FastAPI(title="UptimeWatch", version="0.1.0")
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
    if parsed.username or parsed.password or parsed.port not in (None, 80, 443):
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
    host = urlsplit(url).hostname
    if not host:
        raise ValueError("Missing hostname")
    addresses = await asyncio.wait_for(asyncio.to_thread(socket.getaddrinfo, host, None), timeout=5)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError("Only public IP addresses are allowed")

async def probe(url: str):
    start = time.monotonic()
    status, code, error = "down", None, None
    try:
        await ensure_public_url(url)
        async with httpx.AsyncClient(timeout=5, follow_redirects=False, trust_env=False) as client:
            async with client.stream("GET", url) as response:
                code = response.status_code
                status = "up" if 200 <= code < 400 else "down"
    except (httpx.HTTPError, OSError, ValueError, TimeoutError) as exc:
        error = str(exc)[:300] or type(exc).__name__
    return {"status": status, "status_code": code, "latency_ms": round((time.monotonic()-start)*1000), "error": error}

@app.post("/api/monitors/{monitor_id}/check")
async def check(monitor_id: int):
    with closing(db()) as conn:
        monitor = get_monitor(conn, monitor_id)
    result = await probe(monitor["url"])
    checked_at = datetime.now(timezone.utc).isoformat()
    with closing(db()) as conn, conn:
        get_monitor(conn, monitor_id)
        cur = conn.execute("INSERT INTO checks(monitor_id,checked_at,status,status_code,latency_ms,error) VALUES (?,?,?,?,?,?)", (monitor_id,checked_at,result['status'],result['status_code'],result['latency_ms'],result['error']))
        return {"id": cur.lastrowid, "monitor_id": monitor_id, "checked_at": checked_at, **result}
