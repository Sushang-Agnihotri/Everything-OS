"""File automation. Nothing here deletes; duplicates are moved aside and every move can be undone."""
import datetime as dt
import hashlib
import json
import os
import shutil
import time
import zipfile
from pathlib import Path

from .. import core
from . import P, tool

KINDS = {
    "Images": "jpg jpeg png gif bmp webp svg heic tif tiff",
    "Documents": "pdf doc docx txt rtf odt md ppt pptx",
    "Spreadsheets": "xls xlsx csv ods",
    "Video": "mp4 mkv mov avi wmv webm",
    "Audio": "mp3 wav flac aac m4a ogg",
    "Archives": "zip rar 7z tar gz",
    "Installers": "exe msi apk dmg",
    "Code": "py js ts html css json java c cpp cs go rs sh bat ps1",
}
EXT = {e: k for k, v in KINDS.items() for e in v.split()}
SKIP = {".git", "node_modules", "__pycache__", ".venv", "$RECYCLE.BIN"}


def walk(folder: Path, recursive=True, limit=20000):
    count = 0
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")] if recursive else []
        for n in names:
            p = Path(root) / n
            if n.startswith((".", "~$")) or n.lower() == "desktop.ini" or p.is_symlink() or core.private(p):
                continue
            yield p
            count += 1
            if count >= limit:
                return


def plan_organize(folder, by="type_year"):
    base = core.safe_path(folder, must_exist=True)
    moves, taken = [], set()
    for f in walk(base, recursive=False):
        kind = EXT.get(f.suffix[1:].lower(), "Other")
        year = str(dt.datetime.fromtimestamp(f.stat().st_mtime).year)
        parts = {"type": [kind], "year": [year], "type_year": [kind, year]}[by]
        dest = core.unique(base.joinpath(*parts) / f.name)
        n = 2
        while str(dest).lower() in taken:
            dest = dest.with_name(f"{f.stem} ({n}){f.suffix}")
            n += 1
        taken.add(str(dest).lower())
        moves.append({"from": str(f), "to": str(dest)})
    return {"moves": moves, "count": len(moves)}


def do_moves(moves, label):
    done = []
    try:
        for m in moves:
            src, dst = core.safe_path(m["from"], True), core.safe_path(m["to"])
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst = core.unique(dst)
            shutil.move(str(src), str(dst))
            done.append({"from": str(src), "to": str(dst)})
    finally:
        if done:
            log = core.OUTPUTS / f"undo-{label}-{int(time.time() * 1000)}.json"
            log.write_text(json.dumps(done, indent=1), encoding="utf-8")
    return {"moved": len(done), "moves": done, "undo_file": str(log) if done else None}


ORG = (P("folder", "path", required=True), P("by", default="type_year", options=["type", "year", "type_year"]))


@tool("files.organize", "Organize a folder", "Sort the files in a folder into subfolders by type and/or year.",
      "write", ORG, preview=plan_organize)
def organize(folder, by):
    return do_moves(plan_organize(folder, by)["moves"], "organize")


def plan_rename(folder, find="", replace="", prefix="", number=False):
    base = core.safe_path(folder, must_exist=True)
    moves = []
    for i, f in enumerate(sorted(walk(base, recursive=False)), 1):
        stem = f.stem.replace(find, replace) if find else f.stem
        stem = f"{prefix}{stem}" + (f"_{i:03d}" if number else "")
        if any(c in stem for c in '\\/:*?"<>|'):
            raise ValueError("Names cannot contain \\ / : * ? \" < > |")
        if stem and stem != f.stem:
            moves.append({"from": str(f), "to": str(f.with_name(stem + f.suffix))})
    return {"moves": moves, "count": len(moves)}


@tool("files.rename", "Bulk rename", "Find/replace in file names, add a prefix or numbering.", "write",
      (P("folder", "path", required=True), P("find", default=""), P("replace", default=""), P("prefix", default=""),
       P("number", "bool", "Add numbering", default=False)), preview=plan_rename)
def rename(folder, find, replace, prefix, number):
    return do_moves(plan_rename(folder, find, replace, prefix, number)["moves"], "rename")


@tool("files.undo", "Undo a move or rename", "Reverse the moves recorded in an undo file.", "write",
      (P("undo_file", "path", required=True),))
def undo(undo_file):
    moves = json.loads(core.safe_path(undo_file, True).read_text(encoding="utf-8"))
    return do_moves([{"from": m["to"], "to": m["from"]} for m in reversed(moves)], "undo")


def _digest(p: Path):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@tool("files.duplicates", "Find duplicate files", "List files with identical content.", "read",
      (P("folder", "path", required=True),))
def duplicates(folder):
    by_size = {}
    for f in walk(core.safe_path(folder, True)):
        by_size.setdefault(f.stat().st_size, []).append(f)
    groups = {}
    for size, items in by_size.items():
        if size and len(items) > 1:
            for f in items:
                groups.setdefault(_digest(f), []).append(str(f))
    found = [sorted(g, key=lambda x: (len(x), x)) for g in groups.values() if len(g) > 1]
    return {"groups": found, "extra_copies": sum(len(g) - 1 for g in found)}


def plan_quarantine(folder):
    base = core.safe_path(folder, True)
    moves = [{"from": x, "to": str(base / "_Duplicates" / Path(x).name)}
             for g in duplicates(folder)["groups"] for x in g[1:] if "_Duplicates" not in Path(x).parts]
    return {"moves": moves, "count": len(moves)}


@tool("files.set_aside_duplicates", "Set duplicates aside",
      "Move extra copies into a _Duplicates folder (nothing is deleted).", "write",
      (P("folder", "path", required=True),), preview=plan_quarantine)
def set_aside(folder):
    return do_moves(plan_quarantine(folder)["moves"], "duplicates")


@tool("files.search", "Search files", "Find a word or phrase inside the files of a folder, or files by name.", "read",
      (P("folder", "path", required=True), P("query", required=True), P("content", "bool", "Search inside files", default=True)))
def search(folder, query, content):
    from .documents import extract_text
    words = [w for w in query.lower().split() if len(w) > 1] or [query.lower()]
    hits, reads = [], 0
    for f in walk(core.safe_path(folder, True)):
        name = f.name.lower()
        score = sum(3 for w in words if w in name)
        snippet = ""
        if content and reads < 500 and f.suffix.lower() in (".txt", ".md", ".csv", ".pdf", ".docx", ".xlsx", ".pptx") \
                and f.stat().st_size < 20_000_000:
            reads += 1
            try:
                text = extract_text(f, use_ocr=False)  # searching must stay quick
            except Exception:
                text = ""  # unreadable or password protected file: match on name only
            low = text.lower()
            found = [w for w in words if w in low]
            score += len(found)
            if found:
                i = low.find(found[0])
                snippet = " ".join(text[max(0, i - 60):i + 140].split())
        if score:
            hits.append({"file": str(f), "score": score, "snippet": snippet})
    hits.sort(key=lambda h: -h["score"])
    return {"results": hits[:100], "matched": len(hits)}


@tool("files.list", "List a folder", "Show files with size and modified date.", "read", (P("folder", "path", required=True),))
def list_files(folder):
    rows = [{"name": f.name, "path": str(f), "kind": EXT.get(f.suffix[1:].lower(), "Other"), "bytes": f.stat().st_size,
             "modified": dt.datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="minutes")}
            for f in walk(core.safe_path(folder, True), recursive=False)]
    return {"files": rows, "count": len(rows)}


@tool("files.backup", "Back up a folder", "Zip a folder into a dated archive.", "write",
      (P("folder", "path", required=True), P("destination", "path", "Save into (blank = app outputs)", default="")))
def backup(folder, destination):
    src = core.safe_path(folder, True)
    dest_dir = core.safe_path(destination) if destination else core.OUTPUTS
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = core.unique(dest_dir / f"{src.name}-{dt.date.today()}.zip")
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in walk(src):
            if f != out:
                z.write(f, f.relative_to(src))
                n += 1
    return {"file": str(out), "files_archived": n}
