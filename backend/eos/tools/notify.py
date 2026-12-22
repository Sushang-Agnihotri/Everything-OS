import time

from .. import core
from . import P, tool


@tool("notify.show", "Notify me", "Put a message in your notifications (nothing leaves your computer).", "read",
      (P("message", "text", required=True),))
def show(message):
    notes = core.get("notifications", [])
    notes.insert(0, {"at": time.time(), "task": "", "text": message[:300]})
    core.put("notifications", notes[:50])
    return {"text": message[:300]}
