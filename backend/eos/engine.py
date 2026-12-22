"""Executes plans step by step. Approval is enforced here, not in the planner or the UI."""
import hashlib
import json
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from . import core
from .tools import REGISTRY, check_args

pool = ThreadPoolExecutor(max_workers=4)
_cancel: set[str] = set()
_lock = threading.RLock()
REF = re.compile(r"\{\{ *step([0-9]+)(?:\.([A-Za-z0-9_.]+))? *\}\}")
NETWORK = ("web", "browser", "plugins")
FINAL = ("completed", "failed", "cancelled", "skipped")


def references(value):
    """Every step reference in the raw strings, walked the same way resolve() substitutes them."""
    if isinstance(value, str):
        yield from REF.finditer(value)
    elif isinstance(value, dict):
        for v in value.values():
            yield from references(v)
    elif isinstance(value, list):
        for v in value:
            yield from references(v)


def save(task):
    task["updated"] = time.time()
    core.q("INSERT OR REPLACE INTO tasks VALUES(?,?,?,?,?,?)", task["id"], task["title"], task["status"],
           task["created"], task["updated"], json.dumps(task, default=str))


def load(tid):
    rows = core.q("SELECT data FROM tasks WHERE id=?", tid)
    if not rows:
        raise KeyError("Task not found")
    return json.loads(rows[0][0])


def listing(limit=100):
    return [{"id": r[0], "title": r[1], "status": r[2], "created": r[3], "updated": r[4]}
            for r in core.q("SELECT id,title,status,created,updated FROM tasks ORDER BY created DESC LIMIT ?", limit)]


def previous_result(tid):
    """The last finished result of an earlier task, for follow-up instructions."""
    done = [s["result"] for s in load(tid)["steps"] if s["status"] == "completed" and isinstance(s["result"], dict)]
    if not done:
        raise ValueError("The earlier task has no result to use")
    return done[-1]


def validate(steps, previous=None):
    """Check a plan and return clean step records. Nothing is run."""
    if not steps:
        raise ValueError("The plan has no steps")
    if len(steps) > 25:
        raise ValueError("A plan can have at most 25 steps")
    clean = []
    for i, s in enumerate(steps, 1):
        name, args = s.get("tool"), s.get("args") or {}
        if name not in REGISTRY:
            raise ValueError(f"Step {i}: unknown tool '{name}'")
        refs = list(references(args))
        for m in refs:
            if not (0 if previous is not None else 1) <= int(m.group(1)) < i:
                raise ValueError(f"Step {i} refers to step {m.group(1)}, which does not run before it")
        if not refs:
            check_args(name, args)  # fail early on bad literal arguments
        cond = s.get("only_if") or ""
        if cond and not REF.search(cond):
            raise ValueError(f"Step {i}: a condition must refer to an earlier step, e.g. {{{{step1.changed}}}}")
        clean.append({"tool": name, "title": s.get("title") or REGISTRY[name].title, "args": args, "template": args, "only_if": cond,
                      "status": "pending", "result": None, "error": "", "approved": False,
                      "risk": REGISTRY[name].risk, "preview": None})
    return clean


def create(title, steps, source="manual", trusted=False, previous=None):
    clean = validate(steps, previous)
    task = {"id": uuid.uuid4().hex[:12], "title": title[:200] or clean[0]["title"], "status": "queued",
            "created": time.time(), "steps": clean, "source": source, "trusted": trusted, "previous": previous}
    save(task)
    core.audit("task_created", f"{task['id']} {task['title']} ({source})")
    pool.submit(run, task["id"])
    return task


def _lookup(task, step_no, path):
    value = task.get("previous") if step_no == 0 else task["steps"][step_no - 1]["result"]
    for part in (path or "").split("."):
        if not part:
            continue
        if isinstance(value, list):
            value = value[int(part)] if int(part) < len(value) else None
        elif isinstance(value, dict):
            value = value.get(part)
        else:
            return None
    return value


def resolve(task, args):
    def one(v):
        if isinstance(v, str):
            whole = REF.fullmatch(v.strip())
            if whole:
                return _lookup(task, int(whole.group(1)), whole.group(2))

            def sub(m):
                x = _lookup(task, int(m.group(1)), m.group(2))
                return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, default=str)
            return REF.sub(sub, v)
        if isinstance(v, list):
            return [one(x) for x in v]
        return v
    return {k: one(v) for k, v in args.items()}


def digest(index, step):
    """Identifies one approval request: which step, which tool, which exact arguments."""
    return hashlib.sha256(json.dumps([index, step["tool"], step["args"]], sort_keys=True, default=str).encode()).hexdigest()


def run(tid):
    """Run until finished or until a step needs approval."""
    with _lock:
        task = load(tid)
        if task["status"] != "queued":
            return
        task["status"] = "running"
        save(task)
    for i, step in enumerate(task["steps"]):
        if step["status"] in ("completed", "skipped"):
            continue
        if tid in _cancel:
            return _finish(task, "cancelled")
        tool = REGISTRY.get(step["tool"])
        try:
            if tool is None:
                raise RuntimeError("This tool is no longer available (plugin disabled?)")
            if step["only_if"]:
                cond = resolve(task, {"c": step["only_if"]})["c"]
                if str(cond).strip().lower() in ("", "false", "none", "0", "[]", "{}"):
                    step["status"] = "skipped"
                    save(task)
                    continue
            # after approval run exactly what was shown; resolving again could expand {{...}} found inside results
            args = check_args(step["tool"], step["args"] if step["approved"] else resolve(task, step["args"]))
            # a web request built from an earlier result can carry your data out, whatever its risk; trust never covers it
            leaks = tool.module in NETWORK and any(references(step["template"]))
            auto = task["trusted"] and tool.risk == "write" and not leaks
            if (tool.risk != "read" or leaks) and not step["approved"] and not auto:
                if leaks:
                    step["risk"] = "external"
                # freeze the exact arguments the person is asked to approve
                step["args"] = {k: v for k, v in args.items() if v is not None}
                step["preview"] = tool.preview(**args) if tool.preview else None
                step["digest"] = digest(i, step)
                step["status"] = task["status"] = "waiting_approval"
                save(task)
                core.audit("approval_requested", f"{tid} step {i + 1} {step['tool']}")
                if task["source"] != "manual":
                    notify(task, "waiting for your approval")
                return
            step["status"] = "running"
            save(task)
            core.audit("step_started", f"{tid} {step['tool']}")
            step["result"] = tool.fn(**args)
            step["status"], step["error"] = "completed", ""
        except Exception as e:  # every failure is recorded on the task and in the audit log
            step["status"], step["error"] = "failed", f"{type(e).__name__}: {e}"
            core.audit("step_failed", f"{tid} {step['tool']}: {step['error']}")
            return _finish(task, "failed")
        save(task)
    _finish(task, "cancelled" if tid in _cancel else "completed")


def notify(task, what):
    notes = core.get("notifications", [])
    notes.insert(0, {"at": time.time(), "task": task["id"], "text": f"{task['title']}: {what}"})
    core.put("notifications", notes[:50])


def _finish(task, status):
    task["status"] = status
    _cancel.discard(task["id"])
    save(task)
    core.audit("task_" + status, task["id"])
    if status == "failed" or task["source"] != "manual":
        notify(task, status)


def approve(tid, allow=True, expected=None):
    with _lock:
        task = load(tid)
        if task["status"] != "waiting_approval":
            raise ValueError("This task is not waiting for approval")
        step = next(s for s in task["steps"] if s["status"] == "waiting_approval")
        if allow and expected is not None and expected != step["digest"]:
            raise ValueError("The task moved on since you looked. Check the new details and approve again.")
        if not allow:
            step["status"], task["status"] = "cancelled", "cancelled"
            save(task)
            core.audit("denied", f"{tid} {step['tool']}")
            return task
        step["approved"], step["status"], task["status"] = True, "pending", "queued"
        save(task)
    core.audit("approved", f"{tid} {step['tool']}")
    pool.submit(run, tid)
    return task


def cancel(tid):
    with _lock:
        task = load(tid)
        if task["status"] in FINAL:
            return task
        _cancel.add(tid)
        if task["status"] != "running":
            task["status"] = "cancelled"
            _cancel.discard(tid)
            save(task)
    return task


def retry(tid):
    with _lock:
        task = load(tid)
        if task["status"] not in ("failed", "cancelled"):
            raise ValueError("Only failed or cancelled tasks can be retried")
        for s in task["steps"]:
            if s["status"] not in ("completed", "skipped"):
                s.update(status="pending", error="", approved=False, args=s["template"])
        task["status"] = "queued"
        save(task)
    pool.submit(run, tid)
    return task


def recover():
    """Anything left mid-run by a shutdown is marked failed rather than silently repeated."""
    for t in listing(1000):
        if t["status"] in ("running", "queued"):
            task = load(t["id"])
            for s in task["steps"]:
                if s["status"] == "running":
                    s.update(status="failed", error="Interrupted: the app was closed while this step was running")
            task["status"] = "failed"
            save(task)
