"""Run from the project root with python -m app.viewer."""

import csv
import json
import os
import secrets
import subprocess
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from uuid import UUID

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.events import VIEWER

ROOT = VIEWER.parents[1]
UI = ROOT / "presentation/live"
PORT = 8765
TOKEN = secrets.token_hex(32)
history = deque(maxlen=20000)
guard = threading.Lock()
running = threading.Lock()
status = {"api": None, "ready": False, "nodes": {}}
commands = {
    0: "up",
    4: "idempotent-sends",
    7: "take-down-a-node",
    8: "try-multiple-insertions-at-the-same-time",
}


def record(stage, title, data, trace="", **metadata):
    with guard:
        seq = history[-1]["id"] + 1 if history else 1
        history.append(
            {
                "id": seq,
                "time": metadata.get("time", time.time()),
                "stage": stage,
                "title": title,
                "data": data,
                "trace": trace,
            }
        )


def state():
    return json.loads((VIEWER.parent / "state.json").read_text(encoding="utf-8-sig"))


def observe(stop):
    global status
    with httpx.Client(timeout=1, trust_env=False) as client:
        while not stop.is_set():
            current = {"api": None, "ready": False, "nodes": {}}
            try:
                info = state()
                instance = UUID(info["instance"]).hex
                stats = client.get(f"http://127.0.0.1:{int(info['statsPort'])}/;csv")
                rows = csv.DictReader(stats.text.removeprefix("# ").splitlines())
                current["nodes"] = {
                    r["svname"]: r["status"]
                    for r in rows
                    if r["pxname"] == "cockroach_nodes"
                    and r["svname"] in ("roach1", "roach2", "roach3")
                }
                port = int((VIEWER.parent / f"api-{instance}.port").read_text())
                api = f"http://127.0.0.1:{port}"
                result = client.get(api + "/health/ready")
                if result.headers.get("X-DistDB-Instance") == instance:
                    current.update(api=api, ready=result.status_code == 200)
            except (ValueError, OSError, KeyError, httpx.HTTPError):
                pass
            if current != status:
                record("system", "Cluster readiness changed", current)
                status = current
            stop.wait(1)


@asynccontextmanager
async def lifespan(app):
    VIEWER.parent.mkdir(exist_ok=True)
    VIEWER.write_text(json.dumps({"port": PORT, "token": TOKEN}))
    stop = threading.Event()
    threading.Thread(target=observe, args=(stop,), daemon=True).start()
    try:
        yield
    finally:
        stop.set()
        if VIEWER.exists() and TOKEN in VIEWER.read_text():
            VIEWER.unlink()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.post("/capture")
async def capture(request: Request):
    if not secrets.compare_digest(request.headers.get("x-token", ""), TOKEN):
        raise HTTPException(403)
    record(**await request.json())
    return True


@app.get("/events")
def events(after: int = 0):
    with guard:
        batch = []
        for event in reversed(history):
            if event["id"] <= after <= history[-1]["id"]:
                break
            batch.append(event)
    return dict(events=batch[::-1][:1000], busy=running.locked(), **status)


def execute(n, count):
    try:
        record("system", f"UC-{n:02} started", {"count": count} if n == 8 else {})
        if n in commands:
            args = ["pwsh", "-NoProfile", "-File", "scripts/dev.ps1", commands[n]]
            env = os.environ.copy()
            if n == 8:
                env["DISTDB_DEMO_COUNT"] = str(count)
            with subprocess.Popen(
                args,
                cwd=ROOT,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf8",
                errors="replace",
            ) as proc:
                for line in proc.stdout:
                    if line.strip():
                        record("system", line.strip(), {"command": commands[n]})
                if proc.wait():
                    raise RuntimeError(f"{commands[n]} exited with code {proc.returncode}")
        else:
            from app.scenarios import run

            result = run(n, status["api"], int(state()["sqlPort"]), TOKEN)
            if n in (5, 6):
                with guard:
                    attempts = [
                        e["data"]
                        for e in history
                        if e["trace"] == result["trace_id"]
                        and e["title"] == "Database attempt failed"
                    ]
                if not any(
                    a["will_retry"] and a["sqlstate"] == ("40001" if n == 5 else None)
                    for a in attempts
                ):
                    raise RuntimeError("Expected failed attempt and retry were not observed")
        record(
            "evidence",
            f"UC-{n:02} completed",
            {"command": commands.get(n, "HTTP"), "success": True},
        )
    except Exception as exc:  # noqa: BLE001 - report any worker failure to the presenter
        record("error", f"UC-{n:02} failed", {"reason": str(exc) or type(exc).__name__})
    finally:
        running.release()


class Options(BaseModel):
    count: int = Field(default=30, ge=1, le=120)


@app.post("/run/{n}")
def launch(n: int, options: Options, request: Request):
    if request.headers.get("x-demo") != "1" or n not in range(9):
        raise HTTPException(403)
    if n and not status["ready"]:
        raise HTTPException(409, "Start the system first")
    if not running.acquire(False):
        raise HTTPException(409, "Another demo is running")
    threading.Thread(target=execute, args=(n, options.count)).start()
    return {"started": n}


@app.get("/swagger")
def swagger():
    if not status["api"]:
        raise HTTPException(503, "Start the system first")
    return RedirectResponse(status["api"] + "/docs")


@app.get("/")
def index():
    return FileResponse(UI / "index.html")


@app.get("/{name}")
def asset(name: str):
    if name == "ERD.pdf":
        return FileResponse(ROOT / name)
    if name in ("app.js", "style.css"):
        return FileResponse(UI / name)
    raise HTTPException(404)


if __name__ == "__main__":
    import socket

    # Bind first so a second launch cannot replace the active session token.
    with socket.create_server(("127.0.0.1", PORT)) as listener:
        uvicorn.Server(uvicorn.Config(app, access_log=False)).run(sockets=[listener])
