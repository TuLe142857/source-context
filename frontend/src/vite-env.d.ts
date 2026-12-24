/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Absolute API URL including /api/v1, e.g. http://localhost:8000/api/v1. Required. */
  readonly VITE_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
