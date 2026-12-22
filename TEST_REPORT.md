# Test report (2026-12-22, Windows 11, Python 3.11)
**Automated:** `pytest tests` covers path limits, SSRF, encryption, approval and undo, retry, references/conditions, data cleaning, report formats, invoices, scheduler, API auth, plugins, AI planning with a stand-in model server.

**Manual, live:** web search, page reading, company finder, browser click/extract/screenshot through the filtering proxy; in the UI: organise with approval, automation save, daily schedule, sign-in, dark theme; fresh clone install (76 s), start, stop.

**Automated on GitHub:** tests, clean-Windows install/start/stop, Docker build.

**Not tested:** real AI model, real email account, real plugin services, update.bat, uninstall.bat, every individual button.
