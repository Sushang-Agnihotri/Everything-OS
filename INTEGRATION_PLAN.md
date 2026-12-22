# Integration plan
- Models: one OpenAI-compatible adapter (OpenAI, Gemini, Groq, OpenRouter, Ollama, LM Studio, llama.cpp, custom) plus an Anthropic adapter.
- Browser: Playwright driving Edge/Chrome already on the machine; bundled Chromium only if you ask for it.
- Search: `ddgs` metasearch (no key). Results keep their source URL.
- Email: IMAP/SMTP with an app password. OAuth for Gmail/Outlook is not implemented.
- External workflow engines (n8n, Activepieces): call them through a plugin webhook.
