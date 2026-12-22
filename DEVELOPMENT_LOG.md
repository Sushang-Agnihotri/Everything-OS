# Development log
## 2026-12-22
- Research and licence audit; chose own small engine on permissive libraries.
- Built backend, UI, installers, tests.
- Fixed: port 8765 clash with another local app (now 8777, and instance detection checks identity).
- Fixed eight security review findings (approval re-expansion, browser redirect SSRF, mail TLS, plugin override, data folder exposure, token in page, DNS rebinding, header formulas).
