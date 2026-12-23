import { AnimatePresence, motion } from "framer-motion";
import {
  Archive, CircleHelp, ChevronDown, FolderTree, Gauge, History, Home, Library, Menu, MessageSquare,
  NotebookPen, PanelLeftClose, Plus, Search, Settings, Sparkles, Wrench, X, ChevronRight,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Toasts } from "./components/Toasts";
import { CommandPalette, useFeatureActions } from "./components/CommandPalette";
import { OmniProvider, useOmni } from "./state/OmniContext";
import { ChatPage, FilesPage, HelpPage, HistoryPage, HomePage, SettingsPage, ToolsPage } from "./pages/Core";
import { BackupsPage, HealthPage, NotesTasksPage, PromptsPage, SearchPage } from "./pages/ToolPages";

const PRIMARY = [["Home", Home], ["Chat", MessageSquare], ["Files", FolderTree], ["History", History]] as const;
const MORE = [
  ["Search", Search], ["Prompts", Library], ["Notes", NotebookPen], ["Health", Gauge], ["Backups", Archive], ["Tools", Wrench],
] as const;

function Shell() {
  const o = useOmni();
  const { state, ready, bridgeError, bridge } = o;
  const [page, setPage] = useState("Home");
  const [collapsed, setCollapsed] = useState(false);
  const [mobileNav, setMobileNav] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState("");
  const [palette, setPalette] = useState(false);
  const go = (p: string) => { setPage(p); setMobileNav(false); };
  const actions = useFeatureActions(go);

  useEffect(() => { o.onProjectOpened(() => setPage("Chat")); });
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key === "Escape" && state.busy) o.stop();
      if (e.ctrlKey && e.key.toLowerCase() === "n") { e.preventDefault(); void o.newChat().then(() => go("Chat")); }
      if (e.ctrlKey && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((v) => !v); }
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "f") { e.preventDefault(); go("Search"); }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  });

  const item = (name: string, Icon: typeof Home) => (
    <button key={name} className={`nav-item ${page === name ? "active" : ""}`} onClick={() => go(name)} title={collapsed ? name : undefined}>
      <Icon size={17} />{!collapsed && <span>{name}</span>}
      {name === "Chat" && o.pending.length > 0 && <i className="badge">{o.pending.length}</i>}
    </button>
  );
  const newChat = async () => { await o.newChat(); go("Chat"); };

  let body;
  switch (page) {
    case "Chat": body = <ChatPage go={go} draft={draft} setDraft={setDraft} />; break;
    case "Files": body = <FilesPage />; break;
    case "History": body = <HistoryPage go={go} />; break;
    case "Settings": body = <SettingsPage />; break;
    case "Search": body = <SearchPage search={search} setSearch={setSearch} files={o.files} openFile={() => go("Files")} bridge={bridge} projectPath={state.project} />; break;
    case "Prompts": body = <PromptsPage bridge={bridge} usePrompt={(t) => { setDraft(t); go("Chat"); }} />; break;
    case "Notes": body = <NotesTasksPage bridge={bridge} projectPath={state.project} />; break;
    case "Health": body = <HealthPage bridge={bridge} />; break;
    case "Backups": body = <BackupsPage bridge={bridge} />; break;
    case "Tools": body = <ToolsPage />; break;
    case "Help": body = <HelpPage />; break;
    default: body = <HomePage go={go} actions={actions} />;
  }

  return (
    <div className={`app ${ready ? "" : "connecting"}`}>
      <aside className={`sidebar ${collapsed ? "collapsed" : ""} ${mobileNav ? "mobile-open" : ""}`}>
        <div className="brand-row">
          <div className="brandmark"><Sparkles size={18} /></div>
          {!collapsed && <div className="brand-name">Omni Agent</div>}
          <button className="icon-button collapse" onClick={() => setCollapsed((v) => !v)} aria-label="Collapse sidebar">{collapsed ? <ChevronRight size={17} /> : <PanelLeftClose size={17} />}</button>
          <button className="icon-button mobile-close" onClick={() => setMobileNav(false)} aria-label="Close"><X size={18} /></button>
        </div>
        <button className="new-chat" onClick={() => void newChat()}><Plus size={17} />{!collapsed && <span>New chat</span>}</button>
        <nav className="nav">
          <div className="nav-group">{PRIMARY.map(([n, I]) => item(n, I))}</div>
          <div className="nav-group">
            {!collapsed && <button className="nav-label more-toggle" onClick={() => setMoreOpen((v) => !v)}>MORE TOOLS <ChevronDown size={12} className={moreOpen ? "open" : ""} /></button>}
            {(moreOpen || collapsed || MORE.some(([n]) => n === page)) && MORE.map(([n, I]) => item(n, I))}
          </div>
        </nav>
        <div className="sidebar-bottom">{item("Settings", Settings)}{item("Help", CircleHelp)}</div>
      </aside>
      {mobileNav && <div className="nav-backdrop" onClick={() => setMobileNav(false)} />}
      <main className="main">
        <header className="topbar">
          <button className="icon-button mobile-menu" onClick={() => setMobileNav(true)} aria-label="Menu"><Menu size={18} /></button>
          <div className="page-heading"><h1>{page}</h1>{state.projectName && <span>{state.projectName}</span>}</div>
          <div className="top-actions">
            <span className="status-text" title={state.status}>{state.busy ? state.status : ""}</span>
            <button className="button secondary palette-btn" onClick={() => setPalette(true)}><Search size={14} /> All features <kbd>Ctrl K</kbd></button>
            <button className="provider-pill" onClick={() => go("Settings")}><span className={`status-dot ${o.setup.hasApiKey ? "" : "off"}`} />{state.provider}</button>
          </div>
        </header>
        <AnimatePresence mode="wait">
          <motion.section key={page} className="page" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.12 }}>
            {body}
          </motion.section>
        </AnimatePresence>
      </main>
      <Toasts />
      <CommandPalette open={palette} onClose={() => setPalette(false)} actions={actions} />
      {!ready && (
        <div className="startup-overlay">
          <div className="brandmark"><Sparkles size={18} /></div>
          <strong>{bridgeError ? "Could not connect" : "Starting Omni Agent…"}</strong>
          <span>{bridgeError || "Connecting the interface to your local workspace."}</span>
        </div>
      )}
    </div>
  );
}

export default function App() {
  return <OmniProvider><Shell /></OmniProvider>;
}
