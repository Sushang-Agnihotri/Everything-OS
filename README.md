# Everything OS

**Tell it what to do. Let it do the work.**

![tests](../../actions/workflows/tests.yml/badge.svg)
A free, local-first automation app for your own computer. Type an instruction, read the plan, approve what changes things, get the result.

![Home screen](docs/screenshots/home.png)

## Why
- **Runs on your computer.** No account, no subscription. Works with a free local model, or with your own API key.
- **Asks before acting.** Anything that moves files, sends email or clicks on a website stops and shows you the exact details.
- **Keeps a record.** Every step and failure is logged.

## What it does (0.1)
| Area | Works today |
|---|---|
| Assistant | Plain-language instructions turned into multi-step plans, with follow-ups ("save that as a PDF") (AI model), or common commands without one (organise, search, back up, duplicates, invoices, clean a spreadsheet, compare two files, find companies, research, watch a page) |
| Files | Organise, bulk rename, find and set aside duplicates, search names and contents, back up, undo |
| Documents | PDF, Word, Excel, PowerPoint, text, images and scanned PDFs (OCR with Tesseract); compare two files; ask questions; invoice fields; PDF/Word reports |
| Data | Preview, clean, de-duplicate, merge, pick columns, pivot-style summary with chart |
| Research | Web search, page reading, cited research summaries, company and contact finder, change detection |
| Browser | Visible Edge/Chrome: open, click, fill, extract, screenshot, download |
| Email | Gmail/Outlook over IMAP/SMTP with an app password: read, summarise, draft, send |
| Automations | Ready-made templates and saved step lists with conditions; run once, on a timer, or when a file arrives |
| Plugins | Slack, Discord, Telegram, GitHub, Notion, or your own JSON manifest |

Not there yet: see [ROADMAP.md](ROADMAP.md).

## Install (Windows 11)
1. Install [Python 3.11+](https://www.python.org/downloads/).
2. On this page choose **Code > Download ZIP**, unzip it, and double-click **install.bat**.
3. Double-click **start.bat**. It opens the app and signs your browser in.

`stop.bat` stops it, `update.bat` updates it, `uninstall.bat` removes it (and asks before touching your data).

### Choosing an AI model (optional)
In the app: **Settings > AI providers**. Planning is tested with Ollama's `qwen2.5:3b` (about 2 GB, runs without a graphics card). For a free local model, install [Ollama](https://ollama.com), pull a model, and enter its name. Cloud providers bill you according to their own terms.

### Docker
`docker compose up -d`, then `docker compose exec everything-os python -m eos login-link` for the sign-in link. Browser automation is not available in the container. GitHub builds the image on every change.

## How it fits together
```mermaid
flowchart LR
  UI[Web UI] --> API[FastAPI on 127.0.0.1]
  API --> Planner --> Engine
  Scheduler --> Engine
  Engine -->|approval gate| Tools
  Planner --> Providers[AI providers]
```
Details: [ARCHITECTURE.md](ARCHITECTURE.md) and [SECURITY.md](SECURITY.md).

## Compared with
| | Everything OS | n8n | Open WebUI |
|---|---|---|---|
| Main job | Personal tasks on your PC | Connecting services | Chatting with models |
| Plain-language planning | Yes | Partial | Chat |
| Local file and document actions | Built in | Via nodes | Limited |
| Integrations | Few | Very many | Some |
| Licence | Apache-2.0 | Sustainable Use | Own licence with branding clause |

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under [Apache-2.0](LICENSE).

## Demo video plan (90 seconds)
1. "Organise my Downloads" and the preview gate. 2. Company research to Excel. 3. Save it as a weekly automation. 4. Undo.
