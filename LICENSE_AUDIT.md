# Licence audit

Project licence: **Apache-2.0**. No third-party source is copied into this repository; dependencies are installed from PyPI/npm.

| Dependency | Licence |
|---|---|
| FastAPI, Pydantic, python-docx, openpyxl, python-pptx, ddgs, beautifulsoup4, React, Vite, Tailwind CSS, lucide (ISC) | MIT / ISC |
| Uvicorn, httpx, pypdf, reportlab | BSD |
| Playwright | Apache-2.0 |
| cryptography | Apache-2.0 or BSD |
| Pillow | HPND |

Deliberately excluded: PyMuPDF (AGPL), Firecrawl (AGPL), Paperless-ngx (GPL), n8n / Dify / Open WebUI / AutoGPT Platform (restricted).
Before a release, re-run `pip-licenses` and `npx license-checker` to cover transitive dependencies (not yet done).
