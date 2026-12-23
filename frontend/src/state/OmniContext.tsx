import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { connectBridge, parse } from "../bridge/client";
import type { OmniBridge } from "../bridge/types";

export type ChatMessage = { role: "user" | "assistant"; content: string };
export type FileItem = { path: string; name: string; directory: boolean };
export type ChatInfo = { id: number; title: string; pinned: boolean };
export type PendingChange = { path: string; diff: string; added: number; removed: number; isNew: boolean };
export type Toast = { id: number; level: "info" | "success" | "error"; text: string };
export type Settings = {
  provider: string; model: string; baseUrl: string; customInstructions: string;
  temperature: string; timeout: string; hasApiKey: boolean;
};
export type AppState = {
  project: string; projectName: string; provider: string; providers: string[];
  busy: boolean; status: string; theme: string; accent: string; chatCount: number;
  pending: number; canUndo: boolean;
};
export type Setup = { hasApiKey: boolean; hasModel: boolean; hasProject: boolean };

const EMPTY_STATE: AppState = {
  project: "", projectName: "", provider: "nvidia", providers: ["nvidia"], busy: false, status: "Ready",
  theme: "dark", accent: "Teal", chatCount: 0, pending: 0, canUndo: false,
};
const EMPTY_SETTINGS: Settings = {
  provider: "nvidia", model: "", baseUrl: "", customInstructions: "", temperature: "", timeout: "60", hasApiKey: false,
};

export interface Omni {
  bridge: OmniBridge | null;
  ready: boolean;
  bridgeError: string;
  state: AppState;
  setState: (updater: (s: AppState) => AppState) => void;
  messages: ChatMessage[];
  stream: string;
  error: string;
  dismissError: () => void;
  files: FileItem[];
  chats: ChatInfo[];
  pending: PendingChange[];
  settings: Settings;
  setSettings: (s: Settings) => void;
  setup: Setup;
  toasts: Toast[];
  toast: (level: Toast["level"], text: string) => void;
  dismissToast: (id: number) => void;
  // actions
  send: (text: string) => Promise<boolean>;
  retry: () => Promise<void>;
  stop: () => void;
  newChat: () => Promise<void>;
  openChat: (id: number) => Promise<void>;
  openFolder: () => Promise<void>;
  openZip: () => Promise<void>;
  applyChanges: () => Promise<void>;
  discardChanges: () => Promise<void>;
  undo: () => Promise<void>;
  refreshChats: () => Promise<void>;
  refreshSettings: () => Promise<void>;
  copy: (text: string) => Promise<void>;
  onProjectOpened: (cb: () => void) => void;
}

const Ctx = createContext<Omni | null>(null);

export function useOmni(): Omni {
  const value = useContext(Ctx);
  if (!value) throw new Error("useOmni must be used inside <OmniProvider>");
  return value;
}

export function OmniProvider({ children }: { children: ReactNode }) {
  const [bridge, setBridge] = useState<OmniBridge | null>(null);
  const [ready, setReady] = useState(false);
  const [bridgeError, setBridgeError] = useState("");
  const [state, setStateRaw] = useState<AppState>(EMPTY_STATE);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [stream, setStream] = useState("");
  const [error, setError] = useState("");
  const [files, setFiles] = useState<FileItem[]>([]);
  const [chats, setChats] = useState<ChatInfo[]>([]);
  const [pending, setPending] = useState<PendingChange[]>([]);
  const [settings, setSettings] = useState<Settings>(EMPTY_SETTINGS);
  const [setup, setSetup] = useState<Setup>({ hasApiKey: false, hasModel: false, hasProject: false });
  const [toasts, setToasts] = useState<Toast[]>([]);
  const streamRef = useRef("");
  const streamFlushTimer = useRef<number | null>(null);
  const toastId = useRef(0);
  const projectCallbacks = useRef<(() => void)[]>([]);

  const clearStreamFlush = useCallback(() => {
    if (streamFlushTimer.current !== null) {
      window.clearTimeout(streamFlushTimer.current);
      streamFlushTimer.current = null;
    }
  }, []);
  const queueStreamFlush = useCallback(() => {
    if (streamFlushTimer.current !== null) return;
    streamFlushTimer.current = window.setTimeout(() => {
      streamFlushTimer.current = null;
      setStream(streamRef.current);
    }, 50);
  }, []);

  const dismissToast = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const toast = useCallback((level: Toast["level"], text: string) => {
    const id = ++toastId.current;
    setToasts((t) => [...t.slice(-3), { id, level, text }]);
    window.setTimeout(() => dismissToast(id), level === "error" ? 8000 : 4000);
  }, [dismissToast]);

  const pull = useCallback(async (b: OmniBridge) => {
    const [s, h, c, st, su, f, p] = await Promise.all([
      b.getState(), b.getHistory(), b.getChats(), b.getSettings(), b.getSetup(), b.getFiles(), b.reviewChanges(),
    ]);
    setStateRaw(parse(s, EMPTY_STATE));
    setMessages(parse(h, []));
    setChats(parse(c, []));
    setSettings(parse(st, EMPTY_SETTINGS));
    setSetup(parse(su, { hasApiKey: false, hasModel: false, hasProject: false }));
    setFiles(parse(f, []));
    setPending(parse(p, []));
  }, []);

  useEffect(() => {
    let cancelled = false;
    connectBridge().then((b) => {
      if (cancelled) return;
      setBridge(b);
      const refreshState = () => b.getState().then((r) => setStateRaw(parse(r, EMPTY_STATE)));
      b.chunkReceived.connect((text) => {
        streamRef.current += text;
        queueStreamFlush();
      });
      b.responseComplete.connect((text) => {
        clearStreamFlush();
        streamRef.current = "";
        setStream("");
        setMessages((m) => [...m, { role: "assistant", content: text }]);
        refreshState();
      });
      b.responseFailed.connect((text) => {
        clearStreamFlush();
        // keep whatever arrived before the failure, and show the error separately
        if (streamRef.current.trim()) {
          const partial = streamRef.current;
          setMessages((m) => [...m, { role: "assistant", content: partial }]);
        }
        streamRef.current = "";
        setStream("");
        setError(text);
      });
      b.statusChanged.connect((text) => setStateRaw((s) => ({ ...s, status: text })));
      b.busyChanged.connect((busy) => setStateRaw((s) => ({ ...s, busy })));
      b.noticeRaised.connect((level, text) => {
        if (level === "error" || level === "success") toast(level as Toast["level"], text);
      });
      b.pendingChanged.connect((raw) => { setPending(parse(raw, [])); refreshState(); });
      b.filesLoaded.connect((raw) => setFiles(parse(raw, [])));
      b.chatChanged.connect(() => {
        b.getHistory().then((r) => setMessages(parse(r, [])));
        b.getChats().then((r) => setChats(parse(r, [])));
      });
      b.projectLoaded.connect(() => {
        setError("");
        pull(b).then(() => projectCallbacks.current.forEach((cb) => cb()));
      });
      pull(b).then(() => { if (!cancelled) setReady(true); }).catch((e) => setBridgeError(String(e)));
    }).catch((e: Error) => setBridgeError(e.message));
    return () => { cancelled = true; };
  }, [clearStreamFlush, pull, queueStreamFlush, toast]);

  useEffect(() => () => clearStreamFlush(), [clearStreamFlush]);

  useEffect(() => {
    document.documentElement.dataset.theme = state.theme === "dark" ? "dark" : "light";
  }, [state.theme]);

  const setState = useCallback((updater: (s: AppState) => AppState) => setStateRaw(updater), []);

  const value: Omni = {
    bridge, ready, bridgeError, state, setState, messages, stream, error,
    dismissError: () => setError(""),
    files, chats, pending, settings, setSettings, setup, toasts, toast, dismissToast,
    send: async (text) => {
      const clean = text.trim();
      if (!clean || state.busy || !bridge) return false;
      setError("");
      clearStreamFlush();
      streamRef.current = "";
      setStream("");
      setMessages((m) => [...m, { role: "user", content: clean }]);
      const result = await bridge.sendChat(clean);
      if (result !== "sent") { toast("error", result); return false; }
      return true;
    },
    retry: async () => {
      setError("");
      clearStreamFlush();
      streamRef.current = "";
      await bridge?.retryLast();
    },
    stop: () => { void bridge?.stop(); },
    newChat: async () => {
      await bridge?.newChat();
      clearStreamFlush();
      setMessages([]); setStream(""); streamRef.current = ""; setError("");
    },
    openChat: async (id) => {
      await bridge?.activateChat(String(id));
      setError("");
    },
    openFolder: async () => { await bridge?.openFolder(); },
    openZip: async () => { await bridge?.openZip(); },
    applyChanges: async () => {
      const r = await bridge?.applyChanges();
      if (r && r !== "applying") toast("error", r);
    },
    discardChanges: async () => { await bridge?.discardChanges(); },
    undo: async () => {
      const r = await bridge?.undoChanges();
      if (r && r !== "undo started") toast("info", r);
    },
    refreshChats: async () => { if (bridge) setChats(parse(await bridge.getChats(), [])); },
    refreshSettings: async () => {
      if (!bridge) return;
      setSettings(parse(await bridge.getSettings(), EMPTY_SETTINGS));
      setSetup(parse(await bridge.getSetup(), { hasApiKey: false, hasModel: false, hasProject: false }));
      setStateRaw(parse(await bridge.getState(), EMPTY_STATE));
    },
    copy: async (text) => {
      await bridge?.copyText(text);
      toast("success", "Copied to clipboard");
    },
    onProjectOpened: (cb) => { projectCallbacks.current = [cb]; },
  };

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
