# Contributing
```
install.bat
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest tests
cd frontend && npm install && npm run build
```
- A new action is one `@tool(...)` function in `backend/eos/tools/`; declare its risk honestly and add a test.
- A new integration is usually just a JSON file in `plugins/` (see `slack.json`). Never add code execution to plugins.
- Commit the rebuilt `frontend/dist` with UI changes, so users do not need Node.js.

## Good first issues
- Command-line "undo last organise"
- More invoice date formats
- Export the audit log to CSV
- Notification when a scheduled task needs approval
- A Notion or Google Sheets plugin manifest

## Discussions
Use GitHub Discussions for questions and ideas, issues for bugs and agreed features.
