"""Plugins are declarative JSON manifests describing HTTPS calls.

They contain no code, can only reach the hosts they declare, and every call asks for approval unless
it is a GET. Secrets are stored encrypted and substituted at call time.
"""
import json
import re
from pathlib import Path
from urllib.parse import quote, urlparse

from . import core
from .tools import REGISTRY, P, Tool
from .net import client
from .tools.web import check_url

BUNDLED = Path(__file__).resolve().parents[2] / "plugins"
USER = core.DATA / "plugins"
NAME = re.compile(r"^[a-z][a-z0-9_]{1,30}$")


def validate(m):
    if not NAME.match(m.get("id", "")):
        raise ValueError("Plugin id must be lower-case letters, digits or _")
    for key in ("name", "version", "description", "hosts", "actions"):
        if not m.get(key):
            raise ValueError(f"Plugin is missing '{key}'")
    for a in m["actions"]:
        if not NAME.match(a.get("id", "")) or a.get("method") not in ("GET", "POST"):
            raise ValueError("Each action needs an id and method GET or POST")
        if not a.get("url", "").startswith(("https://", "{")):
            raise ValueError("Action URLs must use https")
    return m


def manifests():
    out = {}
    for folder in (BUNDLED, USER):
        for f in sorted(folder.glob("*.json")):
            try:
                m = validate(json.loads(f.read_text(encoding="utf-8")))
                out.setdefault(m["id"], m)  # a user file can never replace a bundled plugin
            except (ValueError, KeyError, AttributeError) as e:
                core.audit("plugin_invalid", f"{f.name}: {e}")
    return out


def _fill(template, values, encode=False):
    def sub(m):
        v = str(values.get(m.group(1), ""))
        return quote(v, safe="") if encode else v
    return re.sub(r"\{(\w+)\}", sub, template)


def _fill_body(body, values):
    if isinstance(body, str):
        return _fill(body, values)
    if isinstance(body, dict):
        return {k: _fill_body(v, values) for k, v in body.items()}
    if isinstance(body, list):
        return [_fill_body(v, values) for v in body]
    return body


def call(m, action, args):
    secrets = {s: core.get_secret(f"plugin:{m['id']}:{s}") for s in m.get("secrets", [])}
    missing = [k for k, v in secrets.items() if not v]
    if missing:
        raise RuntimeError(f"Configure {m['name']} first: {', '.join(missing)}")
    values = {**args, **secrets}
    url = action["url"]
    # a URL that is itself a secret (webhook) is used as is; otherwise arguments are URL-encoded
    whole = re.fullmatch(r"\{(\w+)\}", url)
    url = secrets.get(whole.group(1), "") if whole else _fill(url, values, encode=True)
    host = urlparse(url).hostname
    if urlparse(url).scheme != "https" or host not in m["hosts"]:
        raise PermissionError(f"{m['name']} may only contact: {', '.join(m['hosts'])}")
    check_url(url)
    headers = {k: _fill(v, values) for k, v in action.get("headers", {}).items()}
    body = _fill_body(action.get("body"), values) if action.get("body") is not None else None
    with client(timeout=60) as c:
        r = c.request(action["method"], url, headers=headers, json=body)
    if r.status_code >= 400:
        # never echo the URL: it may contain a token
        raise RuntimeError(f"{m['name']} returned {r.status_code}: {r.text[:200]}")
    return {"status": r.status_code, "text": r.text[:20000]}


def load():
    for name in [n for n in REGISTRY if n.startswith("plugin_")]:
        del REGISTRY[name]
    enabled = core.get("plugins_enabled", [])
    for pid, m in manifests().items():
        if pid not in enabled:
            continue
        for a in m["actions"]:
            name = f"plugin_{pid}.{a['id']}"
            REGISTRY[name] = Tool(
                name, "plugins", f"{m['name']}: {a.get('title', a['id'])}", a.get("title", a["id"]),
                "read" if a["method"] == "GET" and not a.get("params") else "external",
                [P(x, "text", required=True) for x in a.get("params", [])],
                lambda _m=m, _a=a, **kw: call(_m, _a, kw))


def describe():
    enabled = core.get("plugins_enabled", [])
    return [{"id": p, "name": m["name"], "version": m["version"], "description": m["description"], "hosts": m["hosts"],
             "enabled": p in enabled, "secrets": {s: core.has_secret(f"plugin:{p}:{s}") for s in m.get("secrets", [])},
             "actions": [f"{a['method']} {a.get('title', a['id'])}" for a in m["actions"]]}
            for p, m in manifests().items()]


def install(text):
    m = validate(json.loads(text))
    if (BUNDLED / f"{m['id']}.json").exists():
        raise ValueError(f"'{m['id']}' is a built-in plugin. Give yours a different id.")
    old = manifests().get(m["id"])
    if old != m:  # new or changed: forget saved keys and require turning it on again
        for s in set(m.get("secrets", [])) | set((old or {}).get("secrets", [])):
            core.set_secret(f"plugin:{m['id']}:{s}", "")
        core.put("plugins_enabled", [x for x in core.get("plugins_enabled", []) if x != m["id"]])
    USER.mkdir(parents=True, exist_ok=True)
    (USER / f"{m['id']}.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
    core.audit("plugin_installed", f"{m['id']} {m['version']}")
    return m["id"]
