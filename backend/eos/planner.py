"""Turns an instruction into a plan. Uses the AI model; a small set of common commands also works without one."""
import difflib
import re
from pathlib import Path

from . import core, providers
from .tools import catalog

FOLDERS = {"download": "Downloads", "document": "Documents", "desktop": "Desktop"}


def _folder(text):
    quoted = re.search(r"""["']([A-Za-z]:\\[^"']+|/[^"']+)["']""", text) or re.search(r"([A-Za-z]:\\\S+)", text)
    if quoted:
        return quoted.group(1)
    for word, name in FOLDERS.items():
        if word in text.lower():
            return str(Path.home() / name)
    return ""


def _files(text):
    """Quoted or bare Windows paths that end in a file extension."""
    return [a or b for a, b in re.findall(r"""["']([A-Za-z]:\\[^"']+\.\w{2,5})["']|([A-Za-z]:\\\S+\.\w{2,5})""", text)]


def rules(text):
    t = text.lower()
    folder, url = _folder(text), re.search(r"https?://\S+", text)
    paths = _files(text)
    if len(paths) == 2 and re.search(r"\bcompare\b", t):
        return [{"tool": "documents.compare", "args": {"first": paths[0], "second": paths[1]}}]
    if len(paths) == 1 and paths[0].lower().endswith((".xlsx", ".csv")) and re.search(r"\b(clean|de-?duplicate|duplicates)\b", t):
        return [{"tool": "data.clean", "args": {"file": paths[0]}}]
    if folder and "invoice" in t:
        return [{"tool": "documents.invoices", "args": {"paths": [folder]}}]
    if folder and "duplicate" in t and re.search(r"\b(move|set aside|remove)\b", t):
        return [{"tool": "files.set_aside_duplicates", "args": {"folder": folder}}]
    if folder and re.match(r"\s*(list|show)\b", t):
        return [{"tool": "files.list", "args": {"folder": folder}}]
    if folder and re.search(r"\b(organi[sz]e|sort|tidy|clean up)\b", t):
        by = "type_year" if "year" in t and "type" in t else "year" if "year" in t else "type"
        return [{"tool": "files.organize", "args": {"folder": folder, "by": by}}]
    if folder and "duplicate" in t:
        return [{"tool": "files.duplicates", "args": {"folder": folder}}]
    if folder and re.search(r"\b(back ?up)\b", t):
        return [{"tool": "files.backup", "args": {"folder": folder}}]
    if folder and re.search(r"\b(search|find)\b", t):
        query = text
        for path in _written_paths(text):
            query = query.replace(path, " ")
        query = re.sub(r"(?i)\b(search|find|my|in|the|for|a|folder|downloads?|documents?|desktop|files?|text|word|phrase|inside|containing|with)\b", " ", query)
        query = re.sub(r"""["']{2,}|(?<!\w)["']|["'](?!\w)""", " ", query)
        return [{"tool": "files.search", "args": {"folder": folder, "query": " ".join(query.split())}}]
    if url and re.search(r"\b(monitor|watch|changes?)\b", t):
        return [{"tool": "web.watch", "args": {"url": url.group(0)}}]
    if re.search(r"\b(compan(y|ies)|suppliers?|manufacturers?|distributors?)\b", t) and \
            re.search(r"\b(research|find|collect|list)\b", t):
        n = re.search(r"\b(\d{1,3})\b", t)
        query = re.sub(r"(?i)\b(research|find|collect|list|and|prepare|make|create|an?|the|excel|file|sheet|their|"
                       r"contact|details|\d+)\b", " ", text)
        return [{"tool": "web.find_companies",
                 "args": {"query": " ".join(query.split()).strip(" .,"), "limit": int(n.group(1)) if n else 20}}]
    if url:
        return [{"tool": "web.read", "args": {"url": url.group(0)}}]
    if re.match(r"\s*research\b", t):
        return [{"tool": "web.research", "args": {"topic": text.strip()[8:].strip()}}]
    return None


# optional settings a model likes to invent; they are kept only if the person actually wrote them
ONLY_IF_WRITTEN = ("destination", "attachment", "output", "sheet")


def _written_paths(text):
    found = re.findall(r"""["']((?:[A-Za-z]:\\|/)[^"']+)["']|((?:[A-Za-z]:\\|(?<![\w:/])/)[^\s"',]+)""", text)
    return [(a or b).rstrip(".?!:;") for a, b in found]


def _repair_path(value, written):
    """Small models sometimes drop letters when copying a path: restore what was typed."""
    if isinstance(value, list):
        return [_repair_path(v, written) for v in value]
    if not isinstance(value, str) or value in written:
        return value
    try:
        core.safe_path(value, True)  # never touch the disk with model output except through the guard
        return value
    except (OSError, ValueError):
        pass
    close = difflib.get_close_matches(value, written, n=1, cutoff=0.9)
    return close[0] if close else value


def engine_refs(value):
    from .engine import references
    return any(references(value))


def _tidy(steps, files, text=""):
    """Forgive the common slips of small models without guessing at intent."""
    specs = {t["name"]: {p["name"]: p for p in t["params"]} for t in catalog()}
    out = []
    for s in steps if isinstance(steps, list) else []:
        if not isinstance(s, dict):
            continue
        spec = specs.get(s.get("tool"), {})
        args = {k: v for k, v in (s.get("args") or {}).items() if k in spec and v not in (None, "")}
        written = _written_paths(text)
        for name in list(args):
            value = str(args[name])
            if name in ONLY_IF_WRITTEN and not spec[name]["required"] and value.lower() not in text.lower():
                del args[name]
            elif "{{" in value and not engine_refs(value):
                del args[name]  # a made-up placeholder would be used literally
            elif spec[name]["type"] in ("path", "list") and name in ("folder", "paths", "files", "file", "first", "second"):
                args[name] = _repair_path(args[name], written)
        for name, p in spec.items():
            if name in ("paths", "files") and name not in args and files:
                args[name] = files
            if name in args and p["options"] and args[name] not in p["options"]:
                del args[name]  # fall back to the default
        out.append({"tool": s.get("tool"), "title": str(s.get("title") or ""), "args": args,
                    "only_if": s.get("only_if") or ""})
    return out


def ai_plan(text, files):
    tools = "\n".join(
        f"- {t['name']}: {t['description']} args: "
        + (", ".join(p["name"] + ("*" if p["required"] else "") + (f"({'|'.join(p['options'])})" if p["options"] else "")
                     for p in t["params"]) or "none") for t in catalog())
    system = (
        "You plan tasks for a desktop automation app. Use only these tools (* = required):\n" + tools +
        "\n\nRules: use as few steps as possible. Use only the listed argument names, copy paths exactly, and leave out optional arguments the person did not ask for. A later step can use an earlier "
        "result with {{stepN.field}} (fields: rows, text, file, results, messages). "
        'Return {"title": str, "steps": [{"tool": str, "args": {}}]}. '
        'If the tools cannot do it, return {"steps": [], "reason": str}.\n'
        'Example: {"title": "Tidy downloads", "steps": [{"tool": "files.organize", "args": {"folder": "C:\\\\Users\\\\me\\\\Downloads", "by": "type"}}]}\n'
        f"Home folder: {Path.home()}. Allowed folders: {[str(r) for r in core.roots()]}. Attached files: {files}")
    return providers.chat_json(system, text, object_only=True)


def make_plan(text, files=()):
    """-> {title, steps, planner}"""
    from . import engine
    text = text.strip()
    if not text:
        raise ValueError("Type what you want done")
    files = list(files)
    exact = None if files or re.search(r"\b(then|and (email|send|summari[sz]e|save|write))\b", text.lower()) else rules(text)
    if exact:
        return {"title": text, "steps": exact, "planner": "built-in rules"}
    if providers.configured():
        request, problem = text, ""
        for _ in range(2):  # one chance to repair an invalid plan
            plan = ai_plan(request, files)
            plan = plan if isinstance(plan, dict) else {"steps": plan}
            steps = _tidy(plan.get("steps"), files, text)
            if not steps:
                problem = plan.get("reason") or "The AI could not turn that into a plan"
            else:
                try:
                    engine.validate(steps)
                    return {"title": plan.get("title") or text, "steps": steps, "planner": "ai"}
                except ValueError as e:
                    problem = str(e)
            request = f"{text}\n\nYour previous plan was rejected: {problem}. Return a corrected plan."
        raise ValueError(f"The AI model could not make a usable plan: {problem}")
    steps = [{"tool": "documents.read", "args": {"paths": files}}] if files else rules(text)
    if not steps:
        raise ValueError("Without an AI model I only understand simple commands (organise, list, back up or search a "
                         "folder, find or set aside duplicates, extract invoices, clean a spreadsheet, compare two files, "
                         "find companies, research, watch a page). Set up a model under Settings > AI "
                         "providers for anything else.")
    return {"title": text, "steps": steps, "planner": "built-in rules"}
