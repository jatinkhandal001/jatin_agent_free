import type { OmniBridge } from "./types";

declare global {
  interface Window {
    qt?: { webChannelTransport: unknown };
    QWebChannel?: new (
      transport: unknown,
      callback: (channel: { objects: { omni: OmniBridge } }) => void,
    ) => void;
  }
}

/** Resolve the Python bridge, or reject with a message a person can act on. */
export function connectBridge(timeoutMs = 10000): Promise<OmniBridge> {
  return new Promise((resolve, reject) => {
    if (!window.QWebChannel || !window.qt) {
      reject(new Error("The Python desktop bridge is unavailable. Restart Omni Agent and try again."));
      return;
    }
    const timer = window.setTimeout(
      () => reject(new Error("The Python bridge did not respond. Close and reopen the desktop app.")),
      timeoutMs,
    );
    new window.QWebChannel(window.qt.webChannelTransport, (channel) => {
      window.clearTimeout(timer);
      resolve(channel.objects.omni);
    });
  });
}

/** Parse a JSON string returned by a bridge slot; fall back instead of throwing. */
export function parse<T>(raw: string | undefined | null, fallback: T): T {
  if (!raw) return fallback;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}
