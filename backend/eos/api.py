"""HTTP API. Bound to localhost; every call needs the per-install token and a localhost Host header."""
import asyncio
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from . import autostart, core, engine, planner, plugins, providers, scheduler, tools
from .tools.documents import tesseract

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
MAX_UPLOAD = 100_000_000


def token():
    path = core.DATA / "session.token"
    core.db()
    if not path.exists():
        path.write_text(secrets.token_urlsafe(32))
        path.chmod(0o600)
    return path.read_text()


@contextlib.asynccontextmanager
async def lifespan(app):
    tools.load_all()
    engine.recover()
    job = asyncio.create_task(scheduler.loop())
    yield
    job.cancel()


app = FastAPI(title="Everything OS", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
_hits: list[float] = []


@app.middleware("http")
async def guard(request: Request, call_next):
    host = (request.headers.get("host") or "").rsplit(":", 1)[0]
    if host not in ("127.0.0.1", "localhost", "testserver"):  # blocks DNS rebinding
        return JSONResponse({"detail": "Forbidden host"}, 403)
    if request.url.path.startswith("/api/") and request.url.path != "/api/identify":
        supplied = request.headers.get("x-eos-token") or request.query_params.get("token", "")
        if not secrets.compare_digest(supplied.encode(), token().encode()):
            return JSONResponse({"detail": "Not signed in"}, 401)
        now = time.time()
        _hits[:] = [t for t in _hits if now - t < 10]
        if len(_hits) > 300:
            return JSONResponse({"detail": "Too many requests"}, 429)
        _hits.append(now)
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


for exc, code in ((ValueError, 400), (PermissionError, 403), (FileNotFoundError, 404), (KeyError, 404),
                  (RuntimeError, 400), (OSError, 400)):
    def handler(request, error, code=code):
        return JSONResponse({"detail": str(error).strip("'\"")}, code)
    app.add_exception_handler(exc, handler)


def proof(nonce: str, port: int = core.PORT) -> str:
    """Bound to the port, so another program cannot pass off this server's answer as its own."""
    return hmac.new(token().encode(), f"eos-identify:{port}:{nonce}".encode(), hashlib.sha256).hexdigest()


def usage_stats():
    size = sum(f.stat().st_size for f in core.DATA.rglob("*") if f.is_file())
    disk = shutil.disk_usage(core.DATA)
    return {"data_mb": round(size / 1e6, 1), "disk_free_gb": round(disk.free / 1e9, 1), "cpu_count": os.cpu_count(),
            "cpu_seconds": round(time.process_time(), 1)}


@app.get("/api/status")
def status():
    tasks = engine.listing(500)
    counts = {}
    for t in tasks:
        counts[t["status"]] = counts.get(t["status"], 0) + 1
    return {
        "counts": counts, "recent": tasks[:8],
        "schedules": len([s for s in scheduler.all_schedules() if not s["paused"]]),
        "providers": [{"id": p["id"], "model": p["model"]} for p in providers.configured()],
        "integrations": {"email": core.has_secret("email"), "plugins": core.get("plugins_enabled", []),
                         "ocr": bool(tesseract())},
        "resources": usage_stats(), "notifications": core.get("notifications", [])[:10],
    }


@app.get("/api/tools")
def list_tools():
    return tools.catalog()


@app.post("/api/plan")
def plan(body: dict = Body(...)):
    files = [str(core.safe_path(f, True)) for f in body.get("files", [])]
    previous = engine.previous_result(body["previous"]) if body.get("previous") else None
    result = planner.make_plan(body.get("text", ""), files, previous)
    return engine.create(result["title"], result["steps"], source="manual", previous=previous) | {"planner": result["planner"]}


@app.post("/api/tasks")
def new_task(body: dict = Body(...)):
    return engine.create(body.get("title", ""), body.get("steps", []))


@app.get("/api/tasks")
def tasks():
    return engine.listing()


@app.get("/api/tasks/{tid}")
def task(tid: str):
    return engine.load(tid)


@app.post("/api/tasks/{tid}/{action}")
def task_action(tid: str, action: str, body: dict = Body(default={})):
    actions = {"approve": lambda: engine.approve(tid, True, str(body.get("digest", ""))), "deny": lambda: engine.approve(tid, False),
               "cancel": lambda: engine.cancel(tid), "retry": lambda: engine.retry(tid)}
    if action not in actions:
        raise HTTPException(404, "Unknown action")
    return actions[action]()


@app.post("/api/preview")
def preview(body: dict = Body(...)):
    tool = tools.REGISTRY.get(body.get("tool"))
    if not tool or not tool.preview:
        raise HTTPException(404, "This tool has no preview")
    return tool.preview(**tools.check_args(tool.name, body.get("args", {})))


@app.post("/api/upload")
async def upload(file: UploadFile):
    name = re.sub(r"[^\w.\- ()]", "_", Path(file.filename or "file").name).lstrip(".") or "file"
    out = core.unique(core.UPLOADS / name)
    size = 0
    with out.open("wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD:
                f.close()
                out.unlink()
                raise HTTPException(413, "Files up to 100 MB are supported")
            f.write(chunk)
    return {"path": str(out), "name": out.name}


@app.get("/api/file")
def download(path: str):
    p = core.safe_path(path, True)
    if not p.is_file():
        raise HTTPException(404, "Not a file")
    return FileResponse(p, filename=p.name, content_disposition_type="attachment")


@app.get("/api/settings")
def settings():
    return {"providers": providers.describe(), "roots": core.get("roots") or core.default_roots(),
            "usage": core.get("usage", {}), "email": core.get("email", {}), "has_email_password": core.has_secret("email"),
            "saved": core.get("saved_prompts", []), "data_dir": str(core.DATA), "autostart": autostart.status()}


@app.put("/api/settings/provider/{pid}")
def set_provider(pid: str, body: dict = Body(...)):
    if pid not in providers.PRESETS:
        raise HTTPException(404, "Unknown provider")
    cfg = core.get("providers", {})
    if body.get("preferred"):
        for v in cfg.values():
            v["preferred"] = False
    cfg[pid] = {"model": body.get("model", "").strip(), "base": body.get("base", "").strip(),
                "preferred": bool(body.get("preferred"))}
    core.put("providers", cfg)
    if body.get("key"):
        core.set_secret("ai:" + pid, body["key"].strip())
    if body.get("clear_key"):
        core.set_secret("ai:" + pid, "")
    core.audit("provider_saved", pid)
    return providers.describe()


@app.post("/api/settings/provider/{pid}/test")
def test_provider(pid: str):
    p = next((p for p in providers.configured() if p["id"] == pid), None)
    if not p:
        raise ValueError("Save a model name first")
    try:
        return {"ok": True, "reply": providers._call(p, "Be brief.", "Reply with the word: ready", 200)[:100]}
    except Exception as e:
        return {"ok": False, "reply": str(e)[:300]}


@app.get("/api/settings/provider/{pid}/models")
def provider_models(pid: str):
    if pid not in providers.PRESETS:
        raise HTTPException(404, "Unknown provider")
    try:
        return providers.models(pid)
    except Exception as e:
        raise ValueError(f"Could not list models: {str(e)[:200]}")


@app.put("/api/settings/autostart")
def set_autostart(body: dict = Body(...)):
    return autostart.set_enabled(body.get("enabled") is True)


@app.put("/api/settings/roots")
def set_roots(body: dict = Body(...)):
    roots = []
    for r in body.get("roots", []):
        p = Path(r).expanduser().resolve()
        if not p.is_dir():
            raise ValueError(f"{r} is not a folder")
        if p == Path(p.anchor) or core.DATA == p or p in core.DATA.parents and p != Path.home():
            raise ValueError(f"{r} is too broad to allow")
        roots.append(str(p))
    core.put("roots", roots)
    core.audit("roots_changed", roots)
    return roots


@app.put("/api/settings/email")
def set_email(body: dict = Body(...)):
    core.put("email", {k: str(body.get(k, "")).strip() for k in ("address", "kind", "imap", "smtp", "smtp_port")})
    if body.get("password"):
        core.set_secret("email", body["password"].replace(" ", ""))
    if body.get("clear"):
        core.set_secret("email", "")
    return {"ok": True}


@app.put("/api/settings/saved")
def set_saved(body: dict = Body(...)):
    core.put("saved_prompts", [str(x)[:500] for x in body.get("saved", [])][:50])
    return {"ok": True}


@app.get("/api/workflows")
def list_workflows():
    return scheduler.workflows()


@app.post("/api/workflows")
def save_workflow(body: dict = Body(...)):
    if not body.get("name", "").strip():
        raise ValueError("Name the automation")
    steps = json.loads(json.dumps(body.get("steps", [])).replace("{{new_file}}", "NEWFILE"))
    engine.validate(steps)  # same checks as running it
    return scheduler.save_workflow({k: body.get(k) for k in ("id", "name", "steps")})


@app.delete("/api/workflows/{wid}")
def delete_workflow(wid: str):
    core.q("DELETE FROM workflows WHERE id=?", wid)
    for s in scheduler.all_schedules():
        if s["workflow_id"] == wid:
            core.q("DELETE FROM schedules WHERE id=?", s["id"])
    return {"ok": True}


@app.post("/api/workflows/{wid}/run")
def run_workflow(wid: str):
    w = scheduler.workflow(wid)
    return engine.create(w["name"], w["steps"])


@app.get("/api/schedules")
def schedules():
    return scheduler.all_schedules()


@app.post("/api/schedules")
def add_schedule(body: dict = Body(...)):
    return scheduler.create(body)


@app.post("/api/schedules/{sid}/toggle")
def toggle(sid: str):
    s = next((s for s in scheduler.all_schedules() if s["id"] == sid), None)
    if not s:
        raise KeyError("Schedule not found")
    s["paused"] = not s["paused"]
    s.pop("error", None)
    if not s["paused"] and s["kind"] != "new_file":
        import datetime as dt
        nxt = scheduler.next_run(s, dt.datetime.now())
        s["next_run"] = nxt.isoformat() if nxt else None
    scheduler.save(s)
    return s


@app.delete("/api/schedules/{sid}")
def delete_schedule(sid: str):
    core.q("DELETE FROM schedules WHERE id=?", sid)
    return {"ok": True}


@app.get("/api/plugins")
def list_plugins():
    return plugins.describe()


@app.post("/api/plugins")
def install_plugin(body: dict = Body(...)):
    pid = plugins.install(body.get("manifest", ""))
    plugins.load()
    return {"id": pid}


@app.put("/api/plugins/{pid}")
def configure_plugin(pid: str, body: dict = Body(...)):
    m = plugins.manifests().get(pid)
    if not m:
        raise KeyError("Plugin not found")
    for k, v in body.get("secrets", {}).items():
        if k in m.get("secrets", []) and v:
            core.set_secret(f"plugin:{pid}:{k}", v.strip())
    if "enabled" in body:
        enabled = set(core.get("plugins_enabled", [])) - {pid}
        if body["enabled"]:
            enabled.add(pid)
        core.put("plugins_enabled", sorted(enabled))
        core.audit("plugin_toggled", f"{pid} {body['enabled']}")
    plugins.load()
    return plugins.describe()


@app.get("/api/identify")
def identify(nonce: str = ""):
    """Shows this server holds the key, without the caller having to send it."""
    return {"proof": proof(nonce[:128])}


@app.get("/api/whoami")
def whoami():
    return {"app": "everything-os"}


@app.post("/api/shutdown")
def shutdown():
    core.audit("shutdown")
    threading.Timer(0.5, os._exit, [0]).start()  # SQLite commits per statement; running steps are marked on restart
    return {"ok": True}


@app.get("/api/audit")
def audit():
    return [{"at": r[0], "event": r[1], "detail": r[2]}
            for r in core.q("SELECT at,event,detail FROM audit ORDER BY id DESC LIMIT 200")]


@app.get("/{path:path}")
def ui(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Not found")
    if not DIST.exists():
        return HTMLResponse("<h1>Everything OS</h1><p>The interface is not built. Run install.bat.</p>", 503)
    target = (DIST / path).resolve()
    if path and DIST in target.parents and target.is_file():
        return FileResponse(target)
    return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-store"})
