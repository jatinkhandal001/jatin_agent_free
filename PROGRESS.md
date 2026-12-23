# Progress

## Done
- Data loss: truncated files cannot be overwritten; per-run end marker; CRLF and BOM kept; New chat keeps history.
- Safety: no writes into `.git` or `.omni_backup`; wider secret redaction; prompts are redacted before storage.
- Reliability: partial replies saved; longer, adjustable timeout; long replies no longer cut on redraw.
- Features: chat list (search, rename, pin, delete), regenerate, reuse last request, PDF/DOCX/XLSX reading,
  OpenAI, Anthropic and custom providers, custom instructions, temperature.

- Pages: sidebar, menu bar, dashboard, run project, search, prompts, notes and tasks, health check,
  backup restore, templates, file compare, code saving, clean-up, light/dark themes.

## Tested
- `test_core.py`, `test_features.py` and `ExtrasTests`: 23 tests passed, including live static and Flask servers.
- Request flow and window methods ran against stand-in Qt and OpenAI modules.
- Not done: launching the real window, `test_responsiveness.py`, the Qt tests in `test_extras.py`, live AI calls.

## Pending
- Split `ui.py`; store API keys in the OS keychain (still plain text in `.env`).
- Editing earlier messages, named projects with their own instructions and files, prompt library.
- Copy button on each code block, image input.
- Live artifact editor, web search, code execution, token usage.
- Unused modules in `omni_agent/tools/`.
- Stop still waits for the next chunk or the timeout before the network call ends.

## Next
Run the app and `python -m unittest discover -s tests` on your computer and report any errors.
