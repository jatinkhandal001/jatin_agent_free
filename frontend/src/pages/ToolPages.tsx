import { Archive, FileCode2, FolderOpen, NotebookPen, Search, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { OmniBridge } from "../bridge/types";

type FileItem = { path: string; name: string; directory: boolean };

export function SearchPage({
  search, setSearch, files, openFile, bridge, projectPath,
}: {
  search: string;
  setSearch: (value: string) => void;
  files: FileItem[];
  openFile: (item: FileItem) => void;
  bridge: OmniBridge | null;
  projectPath: string;
}) {
  const [results, setResults] = useState<{ name: string; line: number; text: string }[]>([]);
  const [status, setStatus] = useState("");
  useEffect(() => {
    if (!bridge) return;
    const handler = (raw: string) => {
      const value = JSON.parse(raw);
      if (!Array.isArray(value)) { setStatus(value.error || "Search failed."); setResults([]); return; }
      setResults(value.map(([name, line, text]: [string, number, string]) => ({ name, line, text })));
      setStatus("");
    };
    bridge.searchReady.connect(handler);
    return () => bridge.searchReady.disconnect(handler);
  }, [bridge]);
  const runSearch = async () => {
    setStatus("Searching project files...");
    const result = await bridge?.searchProject(search);
    if (result !== "started") setStatus(result || "");
  };
  const fileMatches = files.filter((item) => item.name.toLowerCase().includes(search.toLowerCase())).slice(0, 50);
  return (
    <div className="content-page">
      <div className="section-heading"><div><h2>Search</h2><p>Find file names and matching text in the current project.</p></div></div>
      <div className="search-box"><Search size={17} /><input value={search} onChange={(event) => setSearch(event.target.value)} onKeyDown={(event) => event.key === "Enter" && void runSearch()} placeholder="Search file names or file contents" /><button className="button secondary" onClick={() => void runSearch()}>Search text</button></div>
      {status && <div className="saved-status search-status">{status}</div>}
      <div className="search-results">
        {fileMatches.map((item) => (
          <button key={item.path} onClick={() => openFile(item)} disabled={item.directory}>
            {item.directory ? <FolderOpen size={16} /> : <FileCode2 size={16} />}<span>{item.name}</span>
          </button>
        ))}
        {results.map((result, index) => (
          <button key={`${result.name}-${result.line}-${index}`} onClick={() => openFile({
            name: result.name, path: `${projectPath}\\${result.name.replace(/\//g, "\\")}`, directory: false,
          })}>
            <FileCode2 size={16} /><span>{result.name}:{result.line} — {result.text}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

export function PromptsPage({
  bridge, usePrompt,
}: {
  bridge: OmniBridge | null;
  usePrompt: (text: string) => void;
}) {
  const [prompts, setPrompts] = useState<Record<string, string>>({});
  const [name, setName] = useState("");
  const [text, setText] = useState("");
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  const refresh = async () => {
    const raw = await bridge?.getPrompts();
    if (raw) setPrompts(JSON.parse(raw));
  };
  useEffect(() => { void refresh(); }, [bridge]);

  const save = async () => {
    const result = await bridge?.savePrompt(name, text);
    if (result !== "ok") { setError(result || "Could not save prompt."); return; }
    setError("");
    setSelected(name);
    await refresh();
  };
  const choose = (key: string) => {
    setSelected(key);
    setName(key);
    setText(prompts[key] || "");
  };
  const remove = async () => {
    if (!selected) return;
    const result = await bridge?.deletePrompt(selected);
    if (result !== "ok") { setError(result || "Could not delete prompt."); return; }
    setSelected("");
    setName("");
    setText("");
    await refresh();
  };

  return (
    <div className="content-page">
      <div className="section-heading"><div><h2>Prompt library</h2><p>Save reusable prompts and send them to the chat.</p></div></div>
      {error && <div className="error-banner">{error}</div>}
      <div className="prompt-library">
        <div className="prompt-list">
          {Object.keys(prompts).sort().map((key) => (
            <button key={key} className={selected === key ? "selected" : ""} onClick={() => choose(key)}>{key}</button>
          ))}
        </div>
        <div className="prompt-editor">
          <label className="field">Prompt name<input value={name} onChange={(event) => setName(event.target.value)} /></label>
          <label className="field">Prompt text<textarea value={text} onChange={(event) => setText(event.target.value)} rows={8} /></label>
          <div className="prompt-actions">
            <button className="button secondary" onClick={() => { setSelected(""); setName(""); setText(""); }}>New prompt</button>
            <button className="button secondary" disabled={!selected} onClick={remove}>Delete</button>
            <button className="button secondary" disabled={!text.trim()} onClick={() => usePrompt(text)}>Use in chat</button>
            <button className="button primary" disabled={!name.trim() || !text.trim()} onClick={save}>Save prompt</button>
          </div>
        </div>
      </div>
    </div>
  );
}

export function NotesTasksPage({ bridge, projectPath }: { bridge: OmniBridge | null; projectPath: string }) {
  const [notes, setNotes] = useState("");
  const [tasks, setTasks] = useState<[string, boolean][]>([]);
  const [entry, setEntry] = useState("");
  const [status, setStatus] = useState("");
  const loaded = useRef(false);
  useEffect(() => {
    loaded.current = false;
    bridge?.getNotesTasks().then((raw) => {
      const data = JSON.parse(raw);
      setNotes(data.notes || "");
      setTasks(data.tasks || []);
      loaded.current = true;
    });
  }, [bridge, projectPath]);
  useEffect(() => {
    if (!bridge || !loaded.current) return;
    const timer = window.setTimeout(() => {
      bridge.saveNotes(notes).then((result) => setStatus(result === "ok" ? "Saved" : result));
    }, 350);
    return () => window.clearTimeout(timer);
  }, [notes, bridge]);
  const persistTasks = async (next: [string, boolean][]) => {
    setTasks(next);
    const result = await bridge?.saveTasks(JSON.stringify(next));
    if (result !== "ok") setStatus(result || "Could not save tasks.");
  };
  const addTask = () => {
    if (!entry.trim()) return;
    void persistTasks([...tasks, [entry.trim(), false]]);
    setEntry("");
  };

  return (
    <div className="content-page">
      <div className="section-heading"><div><h2>Notes & tasks</h2><p>Saved locally for the current project.</p></div><span className="saved-status">{status}</span></div>
      <div className="notes-grid">
        <label className="field">Project notes<textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows={14} placeholder="Write notes for this project..." /></label>
        <div className="tasks-panel">
          <div className="task-entry">
            <input value={entry} onChange={(event) => setEntry(event.target.value)} onKeyDown={(event) => event.key === "Enter" && addTask()} placeholder="Add a task..." />
            <button className="button primary" onClick={addTask}>Add</button>
          </div>
          {tasks.map(([task, done], index) => (
            <div className="task-row" key={`${task}-${index}`}>
              <input type="checkbox" checked={done} onChange={(event) => {
                const next = tasks.map((item, taskIndex) => taskIndex === index ? [item[0], event.target.checked] as [string, boolean] : item);
                void persistTasks(next);
              }} />
              <span className={done ? "done" : ""}>{task}</span>
              <button className="icon-button danger" onClick={() => void persistTasks(tasks.filter((_, taskIndex) => taskIndex !== index))} aria-label="Remove task"><Trash2 size={14} /></button>
            </div>
          ))}
          {tasks.length === 0 && <div className="empty-state">No tasks yet</div>}
        </div>
      </div>
    </div>
  );
}

export function HealthPage({ bridge }: { bridge: OmniBridge | null }) {
  const [report, setReport] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!bridge) return;
    const handler = (result: string) => { setReport(result); setBusy(false); };
    bridge.healthReady.connect(handler);
    return () => bridge.healthReady.disconnect(handler);
  }, [bridge]);
  return (
    <div className="content-page">
      <div className="section-heading">
        <div><h2>Project health</h2><p>Check syntax, merge conflicts, exposed secrets, dependencies and TODOs.</p></div>
        <button className="button primary" disabled={busy} onClick={async () => {
          setBusy(true);
          const result = await bridge?.runHealthCheck();
          if (result !== "started") { setReport(result || "Could not start health check."); setBusy(false); }
        }}>{busy ? "Checking..." : "Run health check"}</button>
      </div>
      <pre className="report-view">{report || "Run a check to see the report."}</pre>
    </div>
  );
}

export function BackupsPage({ bridge }: { bridge: OmniBridge | null }) {
  const [backups, setBackups] = useState<{ name: string; files: string[] }[]>([]);
  const [status, setStatus] = useState("");
  const refresh = async () => {
    const raw = await bridge?.getBackups();
    if (raw) setBackups(JSON.parse(raw));
  };
  useEffect(() => {
    void refresh();
    if (!bridge) return;
    const handler = (raw: string) => setBackups(JSON.parse(raw));
    bridge.backupsLoaded.connect(handler);
    return () => bridge.backupsLoaded.disconnect(handler);
  }, [bridge]);
  return (
    <div className="content-page">
      <div className="section-heading"><div><h2>Backups</h2><p>Snapshots made before applying or saving changes.</p></div><button className="button secondary" onClick={() => void refresh()}>Refresh</button></div>
      {status && <div className="saved-status">{status}</div>}
      <div className="history-list">
        {backups.map((backup) => (
          <div className="history-row" key={backup.name}>
            <div className="history-main"><Archive size={16} /><div><strong>{backup.name}</strong><span>{backup.files.length} file(s): {backup.files.slice(0, 4).join(", ")}</span></div></div>
            <button className="button secondary" onClick={async () => {
              const result = await bridge?.restoreBackup(backup.name);
              setStatus(result || "");
            }}>Restore</button>
          </div>
        ))}
        {backups.length === 0 && <div className="empty-state">No backups for this project.</div>}
      </div>
    </div>
  );
}

export function RecentProjects({ bridge }: { bridge: OmniBridge | null }) {
  const [projects, setProjects] = useState<{ path: string; name: string; favorite: boolean }[]>([]);
  useEffect(() => {
    bridge?.getProjects().then((raw) => setProjects(JSON.parse(raw)));
  }, [bridge]);
  if (!projects.length) return <div className="empty-state"><FolderOpen size={22} />No recent projects yet.</div>;
  return (
    <div className="recent-projects">
      {projects.map((item) => (
        <div className="history-row" key={item.path}>
          <button className="history-main" onClick={() => bridge?.openPath(item.path)}>
            <FolderOpen size={16} /><div><strong>{item.name}</strong><span>{item.path}</span></div>
          </button>
          <button className="icon-button" title={item.favorite ? "Remove favorite" : "Add favorite"} onClick={async () => {
            await bridge?.toggleFavorite(item.path);
            const raw = await bridge?.getProjects();
            if (raw) setProjects(JSON.parse(raw));
          }}>{item.favorite ? "★" : "☆"}</button>
        </div>
      ))}
    </div>
  );
}
