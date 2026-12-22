"""Tool registry. A tool is a function with declared parameters and a risk level.

risk: "read"     - runs without asking
      "write"    - changes files on this computer; needs approval
      "external" - sends something off this computer or submits a form; always needs approval
"""
from dataclasses import dataclass, field


@dataclass
class Tool:
    name: str
    module: str
    title: str
    description: str
    risk: str
    params: list  # [{name, type, label, required, default, options}]
    fn: object
    preview: object = None  # optional fn(**args) -> what would change
    extra: dict = field(default_factory=dict)


REGISTRY: dict[str, Tool] = {}


def P(name, type="string", label=None, required=False, default=None, options=None):
    return {"name": name, "type": type, "label": label or name.replace("_", " ").capitalize(),
            "required": required, "default": default, "options": options}


def tool(name, title, description, risk="read", params=(), preview=None):
    def wrap(fn):
        REGISTRY[name] = Tool(name, name.split(".")[0], title, description, risk, list(params), fn, preview)
        return fn
    return wrap


def check_args(name, args):
    """Validate and coerce arguments; unknown names are rejected."""
    if name not in REGISTRY:
        raise ValueError(f"Unknown tool: {name}")
    spec = {p["name"]: p for p in REGISTRY[name].params}
    unknown = set(args) - set(spec)
    if unknown:
        raise ValueError(f"{name}: unknown argument(s) {', '.join(sorted(unknown))}")
    out = {}
    for key, p in spec.items():
        v = args.get(key)
        if v is None or v == "":
            if p["required"]:
                raise ValueError(f"{name}: '{p['label']}' is required")
            v = p["default"]
        elif p["type"] == "int":
            v = int(v)
        elif p["type"] == "bool":
            v = str(v).lower() in ("1", "true", "yes", "on")
        elif p["type"] == "list" and isinstance(v, str):
            v = [x.strip() for x in v.splitlines() if x.strip()]
        elif p["type"] == "string" and not isinstance(v, str):
            import json
            v = json.dumps(v, ensure_ascii=False, default=str)
        if p["options"] and v not in p["options"]:
            raise ValueError(f"{name}: '{p['label']}' must be one of {', '.join(p['options'])}")
        out[key] = v
    return out


def catalog():
    return [{"name": t.name, "module": t.module, "title": t.title, "description": t.description,
             "risk": t.risk, "params": t.params, "has_preview": bool(t.preview)} for t in REGISTRY.values()]


def load_all():
    from . import ai, browser, data, documents, email, files, notify, web  # noqa: F401
    from .. import plugins
    plugins.load()
