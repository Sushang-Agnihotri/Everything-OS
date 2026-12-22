import hmac
import os
import secrets
import socket
import sys
import threading
import time
import webbrowser

import httpx
import uvicorn

from . import core

PORT = core.PORT
URL = f"http://127.0.0.1:{PORT}"


def running():
    """True only if *our* server answers: it must prove it knows the key, which we never send to find out."""
    from .api import proof
    nonce = secrets.token_hex(16)
    try:
        r = httpx.get(URL + "/api/identify", params={"nonce": nonce}, timeout=3)
        return r.status_code == 200 and hmac.compare_digest(str(r.json().get("proof", "")), proof(nonce, PORT))
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        return False


def port_busy():
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def stop():
    from .api import token
    if not running():
        print("Everything OS is not running.")
        return
    httpx.post(URL + "/api/shutdown", headers={"x-eos-token": token()}, timeout=10)
    print("Everything OS stopped.")


def open_app():
    """Open the browser once our server answers; a first start can take a while."""
    from .api import token
    for _ in range(120):
        if running():
            break
        time.sleep(0.5)
    else:
        return  # never hand the key to something else on the port
    webbrowser.open(f"{URL}/#key={token()}")


def main():
    core.db()
    if sys.argv[1:] == ["stop"]:
        return stop()
    if sys.argv[1:] == ["login-link"]:  # for containers: shown to whoever runs it, never written to logs
        from .api import token
        print(f"{URL}/#key={token()}")
        return
    from .api import token
    token()  # create this install's key at start, before anything asks for it
    browser = not os.environ.get("EOS_NO_BROWSER") and "--background" not in sys.argv
    if running():
        print(f"Already running at {URL}")
        if browser:
            open_app()
        return
    if sys.stdout is None:  # started with pythonw: keep a log instead of a console
        sys.stdout = sys.stderr = open(core.DATA / "server.log", "a", encoding="utf-8", buffering=1)
    if port_busy():
        msg = f"Port {PORT} is used by another program. Set EOS_PORT to a free port and start again."
        print(msg)
        return sys.exit(msg)
    if browser:
        threading.Thread(target=open_app, daemon=True).start()
    print(f"Everything OS is running at {URL}  (data: {core.DATA})")
    uvicorn.run("eos.api:app", host=os.environ.get("EOS_HOST", "127.0.0.1"), port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
