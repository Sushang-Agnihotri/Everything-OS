"""Visible, auditable browser automation with Playwright, using Edge or Chrome already on the machine."""
import time

from .. import core
from ..net import start_proxy
from . import P, tool
from .web import allowed, check_url

ACTIONS = ("goto", "click", "fill", "press", "wait", "extract", "screenshot", "download", "submit")


def parse_steps(steps):
    """One step per line: `action target | value`."""
    out = []
    for line in steps:
        action, _, rest = line.strip().partition(" ")
        target, _, value = rest.partition("|")
        if action not in ACTIONS:
            raise ValueError(f"Unknown browser action '{action}'. Use: {', '.join(ACTIONS)}")
        out.append((action, target.strip(), value.strip()))
    if not out:
        raise ValueError("Add at least one step")
    return out


def _launch(p, headless, proxy):
    errors = []
    # "<-loopback>" stops Chromium from skipping the proxy for localhost
    settings = {"server": f"http://127.0.0.1:{proxy.server_address[1]}", "bypass": "<-loopback>"}
    for channel in ("msedge", "chrome", None):
        try:
            return p.chromium.launch(channel=channel, headless=headless, proxy=settings,
                                     args=["--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])
        except Exception as e:
            errors.append(str(e).splitlines()[0])
    raise RuntimeError("No browser found. Install Edge or Chrome, or run: playwright install chromium. " + errors[-1])


def _locate(page, target):
    """Accept a CSS selector or the visible label/text of an element."""
    if target[:1] in "#.[" or target.startswith("css="):
        return page.locator(target.removeprefix("css=")).first
    for loc in (page.get_by_role("button", name=target), page.get_by_role("link", name=target),
                page.get_by_label(target), page.get_by_placeholder(target), page.get_by_text(target)):
        if loc.count():
            return loc.first
    return page.locator(target).first


def _run(steps, headless):
    from playwright.sync_api import sync_playwright
    parsed = parse_steps(steps)
    log, files, extracted = [], [], []
    with sync_playwright() as p:
        proxy = start_proxy()  # every connection, including redirects, is limited to public addresses
        browser = _launch(p, headless, proxy)
        context = browser.new_context(accept_downloads=True, service_workers="block")  # fresh isolated session
        page = context.new_page()
        page.set_default_timeout(20000)
        try:
            for action, target, value in parsed:
                if action == "goto":
                    url = check_url(target)
                    if not allowed(url):
                        raise PermissionError(f"{url} disallows automated access (robots.txt)")
                    page.goto(url)
                elif action in ("click", "submit"):
                    _locate(page, target).click()
                    page.wait_for_load_state()
                elif action == "fill":
                    el = _locate(page, target)
                    if (el.get_attribute("type") or "").lower() == "password":
                        raise PermissionError("Everything OS does not type passwords into websites")
                    el.fill(value)
                elif action == "press":
                    page.keyboard.press(target)
                    page.wait_for_load_state()
                elif action == "wait":
                    page.wait_for_timeout(min(float(target or 1), 30) * 1000)
                elif action == "extract":
                    texts = page.locator(target or "body").all_inner_texts()
                    found = [t.strip()[:5000] for t in texts[:200] if t.strip()]
                    extracted += found
                    if not found:
                        log.append(f"note: nothing on the page matched '{target or 'body'}'")
                elif action == "screenshot":
                    out = core.unique(core.OUTPUTS / f"screenshot-{int(time.time())}.png")
                    page.screenshot(path=str(out), full_page=True)
                    files.append(str(out))
                elif action == "download":
                    with page.expect_download() as info:
                        _locate(page, target).click()
                    name = info.value.suggested_filename.replace("/", "_").replace("\\", "_")
                    out = core.unique(core.OUTPUTS / name)
                    info.value.save_as(str(out))
                    files.append(str(out))
                if "captcha" in page.url.lower() or page.locator("iframe[src*='captcha']").count():
                    raise PermissionError("The site is showing a CAPTCHA. Everything OS will not bypass it.")
                log.append(f"ok: {action} {target}")
                core.audit("browser", f"{action} {target}")
            return {"log": log, "extracted": extracted, "files": files, "final_url": page.url,
                    "text": "\n".join(extracted) or f"Completed {len(log)} browser steps."}
        finally:
            context.close()
            browser.close()
            proxy.shutdown()
            proxy.server_close()


HELP = "Steps, one per line: goto URL / click TEXT / fill LABEL | value / press Enter / extract CSS / screenshot / download TEXT"


@tool("browser.read", "Browse and capture", "Open a page, take a screenshot and extract text (no clicking or typing).",
      "read", (P("url", required=True), P("selector", default="body"), P("show_window", "bool", default=True)))
def browse(url, selector, show_window):
    return _run([f"goto {url}", f"extract {selector}", "screenshot"], headless=not show_window)


@tool("browser.run", "Run browser steps", HELP, "external",
      (P("steps", "list", HELP, required=True), P("show_window", "bool", default=True)))
def run(steps, show_window):
    return _run(steps, headless=not show_window)
