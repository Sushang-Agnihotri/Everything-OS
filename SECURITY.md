# Security

**Report a problem** through GitHub's private vulnerability reporting. Please do not open a public issue.

## What is protected
- Server listens on localhost, checks the Host header, and needs a per-install key that only the launcher hands to the browser.
- API keys and passwords: AES-256-GCM, master key protected by Windows DPAPI. On Linux/Docker the key file is protected by file permissions only.
- Write and external actions need approval; approved arguments are frozen. Schedules can skip approval for file changes only if you tick it.
- File tools stay inside allowed folders; the app's own data folder is excluded.
- Web requests and browser traffic go only to public addresses, checked at connection time.
- A web or plugin request built from an earlier step's result also asks first.
- Network (UNC) and device paths are refused unless you add the share.
- No tool runs shell commands. Plugins are data, not code.

## Limits
- Single user. There is no multi-user login or roles; do not expose the port to a network.
- Software already running as your Windows user can read your files and the key, as with any desktop app.
- Text from web pages and documents can still mislead an AI model's wording or plan. Read the plan and the approval details.
