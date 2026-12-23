import { Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useOmni } from "../state/OmniContext";

export type FeatureAction = { id: string; label: string; hint: string; group: string; run: () => void };

/** One list of every feature in the app, shared by the palette and the Home grid. */
export function useFeatureActions(go: (p: string) => void): FeatureAction[] {
  const o = useOmni();
  const b = o.bridge;
  const chat = (fn: () => unknown) => () => { go("Chat"); void fn(); };
  return [
    { id: "folder", group: "Project", label: "Open folder", hint: "Load a local project", run: () => void o.openFolder() },
    { id: "zip", group: "Project", label: "Open ZIP", hint: "Import a project archive", run: () => void o.openZip() },
    { id: "new-project", group: "Project", label: "New project from template", hint: "Start from a template", run: () => void b?.createProject() },
    { id: "run", group: "Project", label: "Run project", hint: "Check and run it, then open in browser", run: () => void b?.runProject() },
    { id: "export", group: "Project", label: "Export project as ZIP", hint: "Save a ZIP anywhere", run: () => void b?.exportZip() },
    { id: "new-chat", group: "Chat", label: "New chat", hint: "Ctrl+N", run: () => void o.newChat().then(() => go("Chat")) },
    { id: "chat", group: "Chat", label: "Go to chat", hint: "Ask or request changes", run: () => go("Chat") },
    { id: "history", group: "Chat", label: "Chat history", hint: "Search, rename, pin, delete", run: () => go("History") },
    { id: "regen", group: "Chat", label: "Regenerate last reply", hint: "Try the last request again", run: chat(() => o.retry()) },
    { id: "export-chat", group: "Chat", label: "Export chat as Markdown", hint: "Save this conversation", run: () => void b?.exportChat() },
    { id: "attach", group: "Chat", label: "Attach files to request", hint: "Choose project files", run: chat(() => b?.attachFiles()) },
    { id: "apply", group: "Changes", label: "Apply proposed changes", hint: "Writes files; backups are kept", run: () => void o.applyChanges() },
    { id: "discard", group: "Changes", label: "Discard proposed changes", hint: "Throw away the suggestion", run: () => void o.discardChanges() },
    { id: "undo", group: "Changes", label: "Undo last applied change", hint: "Restore from backup", run: () => void o.undo() },
    { id: "files", group: "Go to", label: "Files & editor", hint: "Browse and edit files", run: () => go("Files") },
    { id: "search", group: "Go to", label: "Search project", hint: "Find text across files", run: () => go("Search") },
    { id: "prompts", group: "Go to", label: "Prompt library", hint: "Saved prompts", run: () => go("Prompts") },
    { id: "notes", group: "Go to", label: "Notes & tasks", hint: "Per-project notes", run: () => go("Notes") },
    { id: "health", group: "Go to", label: "Health check", hint: "Scan the project for problems", run: () => go("Health") },
    { id: "backups", group: "Go to", label: "Backups", hint: "Restore an earlier version", run: () => go("Backups") },
    { id: "tools", group: "Go to", label: "Tools", hint: "More utilities", run: () => go("Tools") },
    { id: "settings", group: "Settings", label: "Settings, API key & model", hint: "Provider, key, instructions", run: () => go("Settings") },
    { id: "theme", group: "Settings", label: "Switch light / dark theme", hint: "Appearance", run: () => {
      const t = o.state.theme === "dark" ? "light" : "dark";
      o.setState((s) => ({ ...s, theme: t })); void b?.setTheme(t);
    } },
    { id: "help", group: "Settings", label: "Help & shortcuts", hint: "How it works", run: () => go("Help") },
    { id: "classic", group: "Settings", label: "Open classic workspace", hint: "Full legacy window", run: () => void b?.openLegacyWorkspace() },
  ];
}

export function CommandPalette({ open, onClose, actions }: { open: boolean; onClose: () => void; actions: FeatureAction[] }) {
  const [q, setQ] = useState("");
  const [i, setI] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useMemo(() => {
    const t = q.trim().toLowerCase();
    return actions.filter((a) => !t || `${a.label} ${a.hint} ${a.group}`.toLowerCase().includes(t));
  }, [q, actions]);
  useEffect(() => { if (open) { setQ(""); setI(0); setTimeout(() => input.current?.focus(), 0); } }, [open]);
  useEffect(() => setI(0), [q]);
  if (!open) return null;
  const pick = (a?: FeatureAction) => { if (a) { onClose(); a.run(); } };
  return (
    <div className="palette-backdrop" onMouseDown={onClose}>
      <div className="palette" role="dialog" aria-label="Command palette" onMouseDown={(e) => e.stopPropagation()}>
        <div className="palette-input"><Search size={16} />
          <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type what you want to do…"
            onKeyDown={(e) => {
              if (e.key === "Escape") onClose();
              if (e.key === "ArrowDown") { e.preventDefault(); setI((n) => Math.min(n + 1, list.length - 1)); }
              if (e.key === "ArrowUp") { e.preventDefault(); setI((n) => Math.max(n - 1, 0)); }
              if (e.key === "Enter") pick(list[i]);
            }} />
        </div>
        <div className="palette-list">
          {list.length === 0 && <div className="empty-state">Nothing matches “{q}”</div>}
          {list.map((a, n) => (
            <button key={a.id} className={`palette-row ${n === i ? "on" : ""}`} onMouseEnter={() => setI(n)} onClick={() => pick(a)}>
              <span className="palette-group">{a.group}</span><strong>{a.label}</strong><small>{a.hint}</small>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
