import {
  ArrowUp, Check, ChevronRight, Code2, FileCode2, FolderOpen, KeyRound, MessageSquarePlus, Notebook, Paperclip,
  Play, RotateCcw, Search, Sparkles, Square, Star, Trash2, Upload, X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { parse } from "../bridge/client";
import { ChangesCard, UndoBar } from "../components/ChangesCard";
import type { FeatureAction } from "../components/CommandPalette";
import { Markdown } from "../components/Markdown";
import { useOmni, type FileItem } from "../state/OmniContext";
import { RecentProjects } from "./ToolPages";

export type Go = (page: string) => void;

/* ---------- Home: guided setup + recent projects ---------- */
export function HomePage({ go, actions }: { go: Go; actions: FeatureAction[] }) {
  const { setup, state, openFolder, openZip, bridge, newChat } = useOmni();
  const steps = [
    { done: setup.hasApiKey && setup.hasModel, title: "Connect an AI provider", hint: "Add your API key and model ID", action: () => go("Settings"), icon: KeyRound },
    { done: setup.hasProject, title: "Open a project", hint: "Pick a folder or a ZIP file", action: () => void openFolder(), icon: FolderOpen },
    { done: state.chatCount > 0, title: "Ask your first question", hint: "Describe what you want changed", action: async () => { await newChat(); go("Chat"); }, icon: MessageSquarePlus },
  ];
  const finished = steps.every((s) => s.done);
  return (
    <div className="dashboard">
      <div className="dashboard-hero">
        <div>
          <span className="eyebrow">{finished ? "WELCOME BACK" : "GET STARTED"}</span>
          <h2>{finished ? "What are we working on?" : "Three steps to your first result"}</h2>
          <p>{finished ? "Open a project, continue a chat, or ask something new." : "Omni Agent reads your project, proposes edits, and only writes after you approve."}</p>
        </div>
      </div>
      {!finished && (
        <ol className="checklist">
          {steps.map((s, i) => (
            <li key={s.title} className={s.done ? "done" : ""}>
              <button onClick={s.action}>
                <span className="check">{s.done ? <Check size={14} /> : i + 1}</span>
                <span><strong>{s.title}</strong><small>{s.hint}</small></span>
                <ChevronRight size={16} />
              </button>
            </li>
          ))}
        </ol>
      )}
      <div className="quick-grid">
        <button className="quick-card" onClick={() => void openFolder()}><div className="quick-icon"><FolderOpen size={18} /></div><div><strong>Open folder</strong><span>Load a local project</span></div><ChevronRight size={16} /></button>
        <button className="quick-card" onClick={() => void openZip()}><div className="quick-icon"><Upload size={18} /></div><div><strong>Open ZIP</strong><span>Import a project archive</span></div><ChevronRight size={16} /></button>
        <button className="quick-card" onClick={() => go("Chat")}><div className="quick-icon"><MessageSquarePlus size={18} /></div><div><strong>Go to chat</strong><span>{state.projectName || "No project open"}</span></div><ChevronRight size={16} /></button>
      </div>
      <h3 className="subhead">Everything you can do</h3>
      {["Project", "Chat", "Changes", "Go to", "Settings"].map((g) => (
        <div key={g} className="feature-group"><span className="palette-group">{g}</span>
          <div className="feature-chips">{actions.filter((a) => a.group === g).map((a) => (
            <button key={a.id} className="chip" title={a.hint} onClick={a.run}>{a.label}</button>
          ))}</div></div>
      ))}
      <h3 className="subhead">Recent projects</h3>
      <RecentProjects bridge={bridge} />
    </div>
  );
}

/* ---------- Chat ---------- */
const SUGGESTIONS = [
  ["Explain this project", "Give me an overview of this project: structure, key files and how it runs."],
  ["Find bugs", "Review the selected files for bugs and propose fixes."],
  ["Add a feature", "I want to add: "],
  ["Write tests", "Write tests for the main logic of this project."],
];

export function ChatPage({ go, draft, setDraft }: { go: Go; draft: string; setDraft: (v: string) => void }) {
  const o = useOmni();
  const { messages, stream, error, state, setup, bridge } = o;
  const end = useRef<HTMLDivElement>(null);
  const area = useRef<HTMLTextAreaElement>(null);
  const [attached, setAttached] = useState<string[]>([]);
  useEffect(() => end.current?.scrollIntoView({ block: "end" }), [messages, stream, error, o.pending]);
  useEffect(() => {
    const el = area.current;
    if (el) { el.style.height = "auto"; el.style.height = Math.min(el.scrollHeight, 220) + "px"; }
  }, [draft]);
  const submit = async () => {
    if (await o.send(draft)) { setDraft(""); setAttached([]); }
  };
  const blocked = !setup.hasApiKey || !setup.hasModel;
  const empty = messages.length === 0 && !stream;
  return (
    <div className="chat-page">
      <div className="chat-scroll">
        {blocked && (
          <div className="banner warn">
            <KeyRound size={16} /> Add an API key and model before chatting.
            <button className="button secondary" onClick={() => go("Settings")}>Open settings</button>
          </div>
        )}
        {empty ? (
          <div className="welcome">
            <div className="welcome-orb"><Sparkles size={22} /></div>
            <h2>{setup.hasProject ? `Working in ${state.projectName}` : "What can I help with?"}</h2>
            <p>{setup.hasProject ? "Ask a question, or pick a starting point." : "Tip: open a project so I can read and edit your files."}</p>
            <div className="suggestions">
              {SUGGESTIONS.map(([t, d]) => (
                <button key={t} className="suggestion" onClick={() => { setDraft(d); area.current?.focus(); }}><span>{t}</span><ChevronRight size={16} /></button>
              ))}
            </div>
            {!setup.hasProject && <button className="button secondary" onClick={() => void o.openFolder()}><FolderOpen size={15} /> Open a project</button>}
          </div>
        ) : (
          <div className="conversation">
            {messages.map((m, i) => (
              <article className={`message ${m.role}`} key={i}>
                <div className="message-avatar">{m.role === "assistant" ? <Sparkles size={15} /> : "You"}</div>
                <div className="message-body">
                  <div className="message-role">
                    {m.role === "assistant" ? "Omni" : "You"}
                    {m.role === "assistant" && <button className="link-button" onClick={() => void o.copy(m.content)}>Copy</button>}
                  </div>
                  {m.role === "assistant" ? <Markdown source={m.content} /> : <div className="message-content">{m.content}</div>}
                </div>
              </article>
            ))}
            {stream && (
              <article className="message assistant streaming">
                <div className="message-avatar"><Sparkles size={15} /></div>
                <div className="message-body"><div className="message-role">Omni</div><Markdown source={stream} /><span className="cursor" /></div>
              </article>
            )}
            {state.busy && !stream && <div className="thinking">{state.status || "Working…"}</div>}
            {error && (
              <div className="banner error">
                <span>{error}</span>
                <button className="button secondary" onClick={() => void o.retry()}><RotateCcw size={14} /> Retry</button>
                <button className="icon-button small" onClick={o.dismissError} aria-label="Dismiss"><X size={14} /></button>
              </div>
            )}
            <ChangesCard />
            <UndoBar />
            <div ref={end} />
          </div>
        )}
      </div>
      <div className="composer-wrap">
        {attached.length > 0 && (
          <div className="attachment-list">{attached.map((n) => <span key={n}><FileCode2 size={12} /> {n}</span>)}</div>
        )}
        <div className="composer">
          <textarea
            ref={area}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void submit(); }
            }}
            placeholder="Ask anything… (Enter to send, Shift+Enter for a new line)"
            rows={1}
          />
          <div className="composer-toolbar">
            <div className="composer-actions">
              <button className="icon-button" title="Attach project files to this request" aria-label="Attach files"
                onClick={async () => { const r = parse<string[]>(await bridge?.attachFiles(), []); setAttached(Array.isArray(r) ? r : []); }}>
                <Paperclip size={17} />
              </button>
              <select value={state.provider} onChange={async (e) => { await bridge?.setProvider(e.target.value); await o.refreshSettings(); }} aria-label="AI provider">
                {state.providers.map((p) => <option key={p}>{p}</option>)}
              </select>
            </div>
            {state.busy ? (
              <button className="send-button stop" onClick={o.stop} title="Stop (Esc)"><Square size={14} fill="currentColor" /></button>
            ) : (
              <button className="send-button" onClick={() => void submit()} disabled={!draft.trim()} title="Send"><ArrowUp size={18} /></button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

/* ---------- Files ---------- */
export function FilesPage() {
  const { files, bridge, state, toast, setup } = useOmni();
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState("");
  const [text, setText] = useState("");
  const [dirty, setDirty] = useState(false);
  const visible = files.filter((f) => f.name.toLowerCase().includes(query.toLowerCase())).slice(0, 500);
  const open = async (f: FileItem) => {
    if (f.directory) return;
    if (dirty && !window.confirm("Discard unsaved edits?")) return;
    const r = parse<{ text?: string; error?: string }>(await bridge?.readFile(f.path), {});
    if (r.error) { toast("error", r.error); return; }
    setSelected(f.path); setText(r.text ?? ""); setDirty(false);
  };
  const save = async () => {
    const r = await bridge?.saveFile(selected, text);
    if (r === "saving") { setDirty(false); toast("success", "File saved (backup kept, Undo available)"); } else toast("error", r || "Could not save");
  };
  useEffect(() => {
    const h = (e: KeyboardEvent) => { if (e.ctrlKey && e.key.toLowerCase() === "s" && selected && dirty) { e.preventDefault(); void save(); } };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  });
  if (!setup.hasProject) {
    return <div className="empty-state big"><FolderOpen size={32} /><strong>No project open</strong><span>Open a folder to browse and edit its files.</span></div>;
  }
  return (
    <div className="workspace">
      <div className="project-toolbar">
        <div className="toolbar-search"><Search size={14} /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Filter files" /></div>
        <button className="button secondary" onClick={() => bridge?.runProject()}><Play size={15} /> Run project</button>
        <button className="button primary" disabled={!selected || !dirty || state.busy} onClick={() => void save()}>Save</button>
      </div>
      <div className="workspace-grid">
        <aside className="explorer">
          <div className="file-tree">
            {visible.map((f) => (
              <button className={`file-row ${selected === f.path ? "active" : ""}`} key={f.path} onClick={() => void open(f)}>
                {f.directory ? <FolderOpen size={14} /> : <FileCode2 size={14} />}<span>{f.name}</span>
              </button>
            ))}
            {visible.length === 0 && <div className="empty-state">No matching files</div>}
          </div>
        </aside>
        <div className="editor">
          <div className="editor-tab">{selected ? selected.split(/[\\/]/).pop() : "No file selected"} {dirty && <span className="dirty-dot" />}</div>
          {selected
            ? <textarea className="code-editor" value={text} onChange={(e) => { setText(e.target.value); setDirty(true); }} spellCheck={false} />
            : <div className="editor-empty"><Code2 size={32} /><span>Select a file to view or edit it</span></div>}
        </div>
      </div>
    </div>
  );
}

/* ---------- History ---------- */
export function HistoryPage({ go }: { go: Go }) {
  const { chats, bridge, openChat, refreshChats } = useOmni();
  const [editing, setEditing] = useState<number | null>(null);
  const [title, setTitle] = useState("");
  const [q, setQ] = useState("");
  const list = chats.filter((c) => c.title.toLowerCase().includes(q.toLowerCase()));
  const act = async (fn: () => Promise<unknown> | undefined) => { await fn(); await refreshChats(); };
  return (
    <div className="content-page">
      <div className="section-heading"><div><h2>Chat history</h2><p>Continue an earlier conversation for this project.</p></div></div>
      <div className="search-box"><Search size={16} /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search chats" /></div>
      <div className="history-list">
        {list.length === 0 && <div className="empty-state">No conversations yet</div>}
        {list.map((c) => (
          <div className="history-row" key={c.id}>
            <button className="history-main" onClick={async () => { await openChat(c.id); go("Chat"); }}>
              <MessageSquarePlus size={16} />
              {editing === c.id
                ? <input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} onClick={(e) => e.stopPropagation()}
                    onKeyDown={(e) => { if (e.key === "Enter") { void act(() => bridge?.renameChat(String(c.id), title)); setEditing(null); } if (e.key === "Escape") setEditing(null); }} />
                : <strong>{c.title}</strong>}
            </button>
            <button className="icon-button" title={c.pinned ? "Unpin" : "Pin"} onClick={() => void act(() => bridge?.toggleChatPin(String(c.id)))}><Star size={15} fill={c.pinned ? "currentColor" : "none"} /></button>
            <button className="icon-button" title="Rename" onClick={() => { setEditing(c.id); setTitle(c.title); }}><Notebook size={14} /></button>
            <button className="icon-button danger" aria-label="Delete conversation" onClick={() => { if (window.confirm("Delete this conversation?")) void act(() => bridge?.deleteChat(String(c.id))); }}><Trash2 size={15} /></button>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ---------- Settings (incl. appearance) ---------- */
export function SettingsPage() {
  const { settings, setSettings, bridge, refreshSettings, toast, state, setState } = useOmni();
  const set = (patch: Partial<typeof settings>) => setSettings({ ...settings, ...patch });
  const changeProvider = async (p: string) => {
    await bridge?.setProvider(p);
    await refreshSettings();
  };
  return (
    <div className="content-page">
      <div className="section-heading">
        <div><h2>Settings</h2><p>Provider, model and appearance. Everything is stored locally.</p></div>
        <button className="button primary" onClick={async () => {
          const r = await bridge?.updateSettings(settings.provider, settings.model, settings.baseUrl, settings.customInstructions, settings.temperature);
          if (r === "ok") { toast("success", "Settings saved"); await refreshSettings(); } else toast("error", r || "Could not save");
        }}>Save changes</button>
      </div>
      <div className="settings-grid">
        <label className="field">Provider
          <select value={settings.provider} onChange={(e) => void changeProvider(e.target.value)}>
            {state.providers.map((p) => <option key={p}>{p}</option>)}
          </select>
        </label>
        <label className="field">Model ID<input value={settings.model} onChange={(e) => set({ model: e.target.value })} placeholder="e.g. the model name from your provider" /></label>
        {settings.provider === "custom" && <label className="field">Base URL<input value={settings.baseUrl} onChange={(e) => set({ baseUrl: e.target.value })} placeholder="https://api.example.com/v1" /></label>}
        <div className="field key-field">
          <span>API key {settings.hasApiKey ? <em className="ok-tag">✓ set</em> : <em className="warn-tag">missing</em>}</span>
          <button className="button secondary" onClick={async () => { await bridge?.configureApiKey(settings.provider); await refreshSettings(); }}>
            {settings.hasApiKey ? "Replace API key" : "Enter API key"}
          </button>
          <small>Entered in a secure native dialog; never passed through the web layer.</small>
        </div>
        <label className="field">Temperature (optional)<input value={settings.temperature} onChange={(e) => set({ temperature: e.target.value })} placeholder="Provider default" /></label>
        <label className="field">Custom instructions<textarea rows={5} value={settings.customInstructions} onChange={(e) => set({ customInstructions: e.target.value })} placeholder="Applied to every request, e.g. coding style" /></label>
        <div className="field">Theme
          <div className="segmented">
            {["dark", "light"].map((t) => (
              <button key={t} className={state.theme === t ? "on" : ""} onClick={() => { setState((s) => ({ ...s, theme: t })); void bridge?.setTheme(t); }}>{t === "dark" ? "Dark" : "Light"}</button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

/* ---------- More tools + Help ---------- */
export function ToolsPage() {
  const { bridge } = useOmni();
  return (
    <div className="content-page">
      <div className="section-heading"><div><h2>Tools</h2><p>Project utilities.</p></div></div>
      <div className="tool-actions">
        <button className="button secondary" onClick={() => bridge?.createProject()}>New project from template</button>
        <button className="button secondary" onClick={() => bridge?.exportZip()}>Export project as ZIP</button>
        <button className="button secondary" onClick={() => bridge?.exportChat()}>Export chat</button>
        <button className="button secondary" onClick={() => bridge?.openTools()}>Command palette</button>
        <button className="button secondary" onClick={() => bridge?.openLegacyWorkspace()}>Open classic workspace</button>
      </div>
    </div>
  );
}

export function HelpPage() {
  const rows: [string, string][] = [
    ["Enter", "Send message"], ["Shift + Enter", "New line"], ["Esc", "Stop current task"],
    ["Ctrl + N", "New chat"], ["Ctrl + K", "Search"], ["Ctrl + S", "Save open file"],
  ];
  return (
    <div className="content-page">
      <div className="section-heading"><div><h2>Help</h2><p>How it works: open a project → ask → review the proposed changes → apply (or undo).</p></div></div>
      <div className="shortcut-list">{rows.map(([k, v]) => <span key={k}><kbd>{k}</kbd><b>{v}</b></span>)}</div>
    </div>
  );
}
