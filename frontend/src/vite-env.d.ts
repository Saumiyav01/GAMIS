/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Origin of a separately hosted GAMIS API, e.g. https://gamis-v4-demo.onrender.com. Empty means same-origin. */
  readonly VITE_API_BASE_URL?: string;
  /** Older name for VITE_API_BASE_URL, still honoured. */
  readonly VITE_API_BASE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
