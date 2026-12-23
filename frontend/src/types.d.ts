declare global {
  interface Window {
    qt?: {
      webChannelTransport: unknown;
    };
    QWebChannel?: new (
      transport: unknown,
      callback: (channel: { objects: { omni: OmniBridge } }) => void,
    ) => void;
  }
}

export interface OmniBridge {
  getState(): Promise<string>;
  sendChat(prompt: string): Promise<string>;
  stop(): Promise<string>;
  openFolder(): Promise<string>;
  openZip(): Promise<string>;
  openPath(path: string): Promise<string>;
  setProvider(provider: string): Promise<string>;
  getHistory(): Promise<string>;
  getChats(): Promise<string>;
  newChat(): Promise<string>;
  activateChat(id: string): Promise<string>;
  renameChat(id: string, title: string): Promise<string>;
  deleteChat(id: string): Promise<string>;
  getFiles(): Promise<string>;
  readFile(path: string): Promise<string>;
  saveFile(path: string, text: string): Promise<string>;
  getSettings(): Promise<string>;
  updateSettings(provider: string, model: string, baseUrl: string, instructions: string, temperature: string): Promise<string>;
  configureApiKey(provider: string): Promise<string>;
  setTheme(theme: string): Promise<string>;
  reviewChanges(): Promise<string>;
  applyChanges(): Promise<string>;
  undoChanges(): Promise<string>;
  exportZip(): Promise<string>;
  runProject(): Promise<string>;
  statusChanged: { connect(callback: (text: string) => void): void };
  chunkReceived: { connect(callback: (text: string) => void): void };
  responseComplete: { connect(callback: (text: string) => void): void };
  responseFailed: { connect(callback: (text: string) => void): void };
  projectLoaded: { connect(callback: (path: string) => void): void };
  chatChanged: { connect(callback: (id: string) => void): void };
}

export {};
