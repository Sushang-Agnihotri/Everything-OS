"""Data directory, SQLite storage, settings, encrypted secrets and audit log."""
import base64
import ctypes
import json
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

DATA = Path(os.environ.get("EOS_DATA") or Path.home() / ".everything-os").resolve()
PORT = int(os.environ.get("EOS_PORT") or 8777)
OUTPUTS = DATA / "outputs"
UPLOADS = DATA / "uploads"

_lock = threading.RLock()
_db = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS secrets(k TEXT PRIMARY KEY, v BLOB);
CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, title TEXT, status TEXT, created REAL, updated REAL, data TEXT);
CREATE TABLE IF NOT EXISTS schedules(id TEXT PRIMARY KEY, data TEXT);
CREATE TABLE IF NOT EXISTS workflows(id TEXT PRIMARY KEY, data TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, event TEXT, detail TEXT);
"""


def db():
    global _db
    with _lock:
        if _db is None:
            for d in (DATA, OUTPUTS, UPLOADS):
                d.mkdir(parents=True, exist_ok=True)
            _db = sqlite3.connect(DATA / "eos.db", check_same_thread=False)
            _db.executescript(SCHEMA)
        return _db


def q(sql, *args):
    with _lock:
        cur = db().execute(sql, args)
        rows = cur.fetchall()
        db().commit()
        return rows


def get(k, default=None):
    rows = q("SELECT v FROM kv WHERE k=?", k)
    return json.loads(rows[0][0]) if rows else default


def put(k, v):
    q("INSERT OR REPLACE INTO kv VALUES(?,?)", k, json.dumps(v))


def audit(event, detail=""):
    q("INSERT INTO audit(at,event,detail) VALUES(?,?,?)", time.time(), event, str(detail)[:2000])


class _Blob(ctypes.Structure):
    _fields_ = [("n", ctypes.c_uint32), ("p", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    """Windows DPAPI: ties the master key to this Windows user account."""
    buf = ctypes.create_string_buffer(data, len(data))
    src = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    dst = _Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dst)):
        raise OSError("Windows could not protect the encryption key")
    try:
        return ctypes.string_at(dst.p, dst.n)
    finally:
        ctypes.windll.kernel32.LocalFree(dst.p)


def _cipher():
    """AES-256-GCM with a random key that is itself protected by DPAPI on Windows."""
    path = DATA / "master.key"
    db()
    with _lock:
        if not path.exists():
            key = AESGCM.generate_key(256)
            path.write_bytes(_dpapi(key, True) if sys.platform == "win32" else key)
            path.chmod(0o600)
        raw = path.read_bytes()
    return AESGCM(_dpapi(raw, False) if sys.platform == "win32" else raw)


def set_secret(k, value: str):
    if value:
        nonce = os.urandom(12)
        q("INSERT OR REPLACE INTO secrets VALUES(?,?)", k, nonce + _cipher().encrypt(nonce, value.encode(), k.encode()))
    else:
        q("DELETE FROM secrets WHERE k=?", k)


def get_secret(k) -> str:
    rows = q("SELECT v FROM secrets WHERE k=?", k)
    if not rows:
        return ""
    blob = rows[0][0]
    return _cipher().decrypt(blob[:12], blob[12:], k.encode()).decode()


def has_secret(k) -> bool:
    return bool(q("SELECT 1 FROM secrets WHERE k=?", k))


# ---- file boundaries ----
def default_roots():
    home = Path.home()
    return [str(p) for p in (home / "Documents", home / "Downloads", home / "Desktop") if p.exists()]


def roots():
    allowed = get("roots") or default_roots()
    return [Path(r).resolve() for r in allowed] + [OUTPUTS, UPLOADS]


def private(path: Path) -> bool:
    """The app's own folder (keys, database, token) is off limits except outputs and uploads."""
    path = path.resolve()  # short (8.3) names and links must not slip past
    return (path == DATA or DATA in path.parents) and not any(path == d or d in path.parents for d in (OUTPUTS, UPLOADS))


def safe_path(p, must_exist=False) -> Path:
    """Resolve a user/model supplied path and refuse anything outside the allowed folders."""
    if not p:
        raise ValueError("A path is required")
    raw = Path(os.path.expanduser(str(p)))
    if not raw.is_absolute():
        raw = OUTPUTS / raw
    # opening a \\\\server path makes Windows send sign-in data there, so refuse before touching it
    text = str(raw).replace("/", "\\")
    if text.startswith("\\\\"):
        shares = [str(r).replace("/", "\\").rstrip("\\").lower() + "\\" for r in get("roots") or []]
        if not any((text.lower() + "\\").startswith(s) for s in shares if s.startswith("\\\\")):
            raise PermissionError("Network and device paths are blocked unless you add the share to Allowed folders")
    path = raw.resolve()
    if private(path):
        raise PermissionError("That file is private to Everything OS")
    if not any(path == r or r in path.parents for r in roots()):
        raise PermissionError(f"{path} is outside the allowed folders. Add it under Settings > Allowed folders.")
    if must_exist and not path.exists():
        raise FileNotFoundError(f"{path} does not exist")
    return path


def unique(path: Path) -> Path:
    """Never overwrite: add (2), (3)... to an existing name."""
    n, out = 2, path
    while out.exists():
        out = path.with_name(f"{path.stem} ({n}){path.suffix}")
        n += 1
    return out


def b64(s: str) -> str:
    return base64.b64encode(s.encode()).decode()
