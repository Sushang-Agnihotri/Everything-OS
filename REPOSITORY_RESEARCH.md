# Repository research (GitHub API, 2026-12-22)

| Repository | Stars | Does | Verdict |
|---|---|---|---|
| langgenius/dify | 163k | LLM app platform | Not used: modified Apache with multi-tenant and branding conditions; heavy multi-container stack |
| open-webui/open-webui | 161k | Chat UI for local/remote models | Not used: branding clause; duplicates our UI |
| NousResearch/hermes-agent | 275k | Self-improving agent | Not used: licence not machine-detected, review before any reuse |
| Significant-Gravitas/AutoGPT | 188k | Agent platform | Not used: platform folder is PolyForm Shield |
| microsoft/autogen | 62k | Multi-agent framework | Not used: archived |
| crewAIInc/crewAI | 62k | Multi-agent framework (MIT) | Candidate later; large dependency tree |
| n8n-io/n8n | 214k | Workflow engine | Not embedded (Sustainable Use License). Reachable by HTTP plugin/webhook |
| activepieces/activepieces | 26k | Workflow engine (MIT core, EE folders) | Optional external service via webhook |
| triggerdotdev/trigger.dev | 17k | Background jobs (Apache-2.0) | Not needed locally |
| browser-use/browser-use | 124k | LLM browser agent (MIT) | Candidate later; needs a strong model |
| microsoft/playwright | 103k | Browser automation (Apache-2.0) | **Used** |
| firecrawl/firecrawl | 222k | Web scraping API | Not bundled (AGPL-3.0); self-host separately if wanted |
| ollama/ollama | 191k | Local models (MIT) | **Supported** over its HTTP API, not bundled |
| ggml-org/llama.cpp | 140k | Inference (MIT) | Supported through its OpenAI-compatible server |
| paperless-ngx/paperless-ngx | 49k | Document archive (GPL-3.0) | Not bundled |
| apache/tika | 4k | Extraction (Apache-2.0, Java) | Not used: Python libraries avoid a JVM |
| langfuse/langfuse | 39k | LLM observability (MIT core) | Not needed; tokens logged locally |
| PrefectHQ/prefect | 24k | Orchestration (Apache-2.0) | Not used: too heavy for a desktop install |

"Used/Supported" means integrated; everything else was assessed from licence, activity and purpose, not installed or benchmarked.
