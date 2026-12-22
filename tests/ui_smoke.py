"""Opens every screen in a real browser against a throwaway server. Fails on any script or request error."""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))  # a port nothing else is using
    PORT = str(s.getsockname()[1])
data = Path(tempfile.mkdtemp())
env = dict(os.environ, EOS_DATA=str(data), EOS_PORT=PORT, EOS_NO_BROWSER="1")
server = subprocess.Popen([sys.executable, "-m", "eos"], cwd=ROOT / "backend", env=env)
try:
    for _ in range(200):
        assert server.poll() is None, "our server did not start"
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", int(PORT))) == 0:
                break
        time.sleep(0.3)
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge" if os.name == "nt" else None)
        page = browser.new_page()
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("console", lambda m: m.type == "error" and problems.append(m.text))
        base = f"http://127.0.0.1:{PORT}/"
        page.goto(base + "#key=" + (data / "session.token").read_text())
        expect(page.get_by_role("heading", name="What should I do?")).to_be_visible()

        titles = {"assistant": "Assistant", "automations": "Automations", "browser": "Browser agent",
                  "research": "Research", "documents": "Documents", "files": "Files", "data": "Data workspace",
                  "email": "Email", "scheduler": "Scheduler", "plugins": "Plugins", "history": "Task history",
                  "settings": "Settings"}
        for route, title in titles.items():
            page.evaluate(f"location.hash = '{route}'")
            expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
            page.wait_for_timeout(600)
            for summary in page.locator("main details > summary").all():  # open every form
                if summary.is_visible():
                    summary.click()

        # save a ready-made automation and run it: it must stop at the approval gate
        work = data / "outputs" / "demo"
        work.mkdir(parents=True)
        (work / "a.txt").write_text("x")
        page.evaluate("location.hash = 'automations'")
        page.get_by_role("button", name="Tidy Downloads").click()
        page.get_by_label("Folder", exact=False).first.fill(str(work))
        page.get_by_role("button", name="Save automation").click()
        page.get_by_role("button", name="Run now").click()
        page.get_by_role("button", name="Approve and run").click()
        page.get_by_role("button", name="Undo file changes").wait_for()
        assert list(work.rglob("a.txt"))[0].parent != work, "file was not moved"
        assert not problems, problems
        browser.close()
    print("UI smoke test passed")
finally:
    server.terminate()
