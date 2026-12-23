# Omni Agent

Windows: double-click `start.bat`. macOS/Linux: `./start.sh`. Needs Python 3.11+.
Open **Settings** and add your API key and model ID for the chosen provider.

1. Open a folder, upload a ZIP, or drag either onto the window.
2. Tick files (optional), then ask or pick an action.
3. **Review changes**, then Apply. Originals are saved in `.omni_backup/`, and an updated ZIP is created next to the project. Saving an edited file or undoing a change also creates a fresh ZIP.
4. Use **Export as ZIP** to choose a different destination or export without applying changes. ZIPs are saved locally; the status bar shows the generated file path.

`build_exe.bat` (run after `start.bat` once) makes a standalone Windows exe.
Project code is sent to the provider you select. `.env*`, `.pem` and `.key` files are never sent or exported.
Keep your own `.env` private when copying the app folder.

## Everyday tools
Ultra Pro upgrade (then Review changes, Apply, Continue), file search, double-click to edit, Undo, Copy reply, Top/Latest.
Undo covers changes made since the project was opened.

## Interface
- Code in replies is syntax highlighted.
- Task shortcuts are under **Quick actions**; **Files** hides the sidebar on small screens.
- A counter shows how much of the 20,000-character request limit you have used.

| Shortcut | Action |
| --- | --- |
| Ctrl+Enter | Send |
| Ctrl+O | Open folder |
| Ctrl+K | Search files |
| Ctrl+L | Write a request |
| Ctrl+N | New chat (earlier chats are kept) |
| Ctrl+H | Chat history: search, rename, pin, delete |
| Ctrl+R | Regenerate the last reply |
| Ctrl+B | Show or hide files |
| Esc | Stop the current task |
| F1 | Show shortcuts |

## Setup
`pip install -r requirements.txt`, then `python run.py`. Add an API key and model in Settings.

## Features added
- **Export chat** saves the current conversation as Markdown.
- Review changes shows a coloured diff. The window title shows the Git branch.
- Temporary network errors are retried twice, only if no reply text has arrived.
- The sidebar hides on narrow windows.

## New in this version
- Multiple chats per project. Old history is converted on first start; a copy is kept as `data/chats.sqlite3.bak`.
- Tick PDF, Word (.docx) or Excel (.xlsx) files to ask about them. They are read-only.
- Files too large to send in full can no longer be overwritten.
- OpenAI, Anthropic and custom OpenAI-compatible providers, plus instructions, temperature and timeout settings.
- Exports keep `.git`, `build` and `dist` from opened folders. Secrets, dependencies and backups are left out.
  Uploaded ZIPs are unpacked without `.git`, so their updated ZIP has none either.

## Pages and new tools
Left sidebar: Dashboard, Workspace, Run Project, Chats, Search, Prompts, Notes & Tasks, Health Check,
Backups, Tools, Appearance, Help. There is also a menu bar.

**Check & Run a ZIP** (Dashboard) checks a project, shows the commands, runs it after you confirm,
and opens it in the browser. Project code is not sandboxed: run only code you trust.
It handles static sites, Flask, FastAPI, Django, Streamlit, npm projects and Python scripts.

## Upgrading
Copy your old `.env` and `data` folder into the new folder. Keep the old folder until you have checked the new one.

## Security
- Common key, token and password patterns are hidden before requests are sent. This is not exhaustive, so do not rely on it alone.
- Changes that would write the placeholder into a file are skipped.
- API keys are stored as plain text in `.env` beside the app. Do not share that file.

## Architecture
`ui.py` (window and background tasks), `project.py` (files, context, apply, export), `providers.py` (AI calls),
`memory.py` (chat history), `extras.py` (redaction, retry, logging), `theme.py` (styles).

## Omni Agent V6 React interface
The desktop window now uses a React + TypeScript frontend backed by Qt WebEngine and QWebChannel.
The Python modules remain the source of truth for AI calls, chat storage, project operations and settings.
The existing full PySide6 workspace is preserved and can be reopened from **Tools → Open full legacy workspace**.
API keys are entered through a masked native Python dialog; they are not sent through the React bridge.
When Qt is running with the offscreen platform (such as automated tests), the app keeps the native interface
instead of starting Qt WebEngine.

Build the interface:
```bat
cd frontend
npm install
npm run build
```

Then run `python run.py` or `start.bat`.

## Troubleshooting
Errors are logged to `data/omni.log`. Run tests with `python -m unittest discover -s tests`.

## Get your ZIP
Press **Get ZIP**, or type "give me zip". For uploaded ZIPs the file is saved in your Downloads folder.

## Commands
Press Ctrl+P for ZIP actions, chat tools, snippets, request history (Alt+Up/Down), view options and project reports.
