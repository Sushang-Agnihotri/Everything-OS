"""Runs saved workflows on a timetable or when a new file appears in a folder."""
import asyncio
import datetime as dt
import json
import uuid

from . import core, engine

KINDS = ("once", "interval", "daily", "weekly", "monthly", "new_file")


def next_run(s, now: dt.datetime):
    kind = s["kind"]
    if kind == "new_file":
        return None
    if kind == "interval":
        return now + dt.timedelta(minutes=max(1, int(s.get("minutes", 60))))
    if kind == "once":
        when = dt.datetime.fromisoformat(s["at"])
        return when if when > now else None
    hour, minute = map(int, s.get("time", "09:00").split(":"))
    t = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if kind == "daily":
        return t if t > now else t + dt.timedelta(days=1)
    if kind == "weekly":
        t += dt.timedelta(days=(int(s.get("weekday", 0)) - now.weekday()) % 7)
        return t if t > now else t + dt.timedelta(days=7)
    day = min(max(int(s.get("day", 1)), 1), 28)
    t = t.replace(day=day)
    if t <= now:
        t = t.replace(year=t.year + (t.month == 12), month=t.month % 12 + 1)
    return t


def all_schedules():
    return [json.loads(r[0]) for r in core.q("SELECT data FROM schedules")]


def save(s):
    core.q("INSERT OR REPLACE INTO schedules VALUES(?,?)", s["id"], json.dumps(s))


def workflows():
    return [json.loads(r[0]) for r in core.q("SELECT data FROM workflows")]


def workflow(wid):
    rows = core.q("SELECT data FROM workflows WHERE id=?", wid)
    if not rows:
        raise KeyError("Workflow not found")
    return json.loads(rows[0][0])


def save_workflow(w):
    w["id"] = w.get("id") or uuid.uuid4().hex[:12]
    core.q("INSERT OR REPLACE INTO workflows VALUES(?,?)", w["id"], json.dumps(w))
    return w


def create(data):
    if data.get("kind") not in KINDS:
        raise ValueError("Unknown schedule type")
    workflow(data["workflow_id"])
    s = {k: data.get(k) for k in ("workflow_id", "kind", "time", "weekday", "day", "minutes", "at", "folder")}
    s = {k: v for k, v in s.items() if v is not None}
    s.update(id=uuid.uuid4().hex[:12], paused=False, trusted=bool(data.get("trusted")), last_run=None)
    if s["kind"] == "new_file":
        folder = core.safe_path(s.get("folder"), True)
        s["folder"], s["seen"] = str(folder), [f.name for f in folder.iterdir() if f.is_file()]
    nxt = next_run(s, dt.datetime.now())
    if s["kind"] == "once" and not nxt:
        raise ValueError("Choose a time in the future")
    s["next_run"] = nxt.isoformat() if nxt else None
    save(s)
    return s


def fire(s, new_file=""):
    w = workflow(s["workflow_id"])
    steps = json.loads(json.dumps(w["steps"]).replace("{{new_file}}", json.dumps(new_file)[1:-1]))
    return engine.create(w["name"], steps, source="schedule", trusted=s["trusted"])


def tick(now=None):
    now = now or dt.datetime.now()
    for s in all_schedules():
        if s["paused"]:
            continue
        try:
            if s["kind"] == "new_file":
                folder = core.safe_path(s["folder"], True)
                files = {f.name: f for f in folder.iterdir()
                         if f.is_file() and not f.name.endswith((".tmp", ".crdownload", ".part"))}
                for name in sorted(set(files) - set(s["seen"])):
                    if now.timestamp() - files[name].stat().st_mtime < 5:
                        continue  # still being written
                    s["seen"].append(name)
                    s["last_run"] = now.isoformat()
                    save(s)
                    fire(s, str(files[name]))
            elif s["next_run"] and dt.datetime.fromisoformat(s["next_run"]) <= now:
                nxt = next_run(s, now)  # advance first so a failure cannot loop
                s["next_run"], s["last_run"] = nxt.isoformat() if nxt else None, now.isoformat()
                save(s)
                fire(s)
        except Exception as e:
            core.audit("schedule_failed", f"{s['id']}: {e}")
            s["paused"], s["error"] = True, str(e)
            save(s)


async def loop():
    while True:
        await asyncio.to_thread(tick)
        await asyncio.sleep(20)
