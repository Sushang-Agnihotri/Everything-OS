# Architecture

One local process: FastAPI serves the API and the built React app on 127.0.0.1.

```
React UI ──HTTP (session token)──> FastAPI
                                    ├─ Planner   (LLM -> JSON plan; rule fallback)
                                    ├─ Engine    (run steps, pause for approval, retry, cancel, audit)
                                    ├─ Scheduler (asyncio loop, SQLite)
                                    ├─ Tools     (files, documents, data, web, browser, email, notify, ai)
                                    ├─ Plugins   (declarative HTTP manifests, no code execution)
                                    └─ Providers (OpenAI-compatible, Anthropic)
SQLite: tasks, schedules, workflows, settings, secrets (encrypted), audit
```

## Safety model
- Planning never executes. The engine accepts only registered tools with validated arguments.
- Each tool declares a risk: `read`, `write`, `external`. `write` and `external` pause for approval.
- Unattended (scheduled) runs still pause unless that schedule was explicitly marked trusted; trust covers `write`, never `external`.
- File tools work only inside folders you allow. Web tools refuse private and loopback addresses (SSRF).
- Web/document text is passed to the model as data and cannot add steps to a running plan.
- No shell-execution tool exists.
