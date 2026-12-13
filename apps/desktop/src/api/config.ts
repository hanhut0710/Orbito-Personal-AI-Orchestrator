/**
 * Backend connection bootstrapper implementing ADR-0003.
 *
 * - Inside Tauri 2 Managed Mode: invokes the Rust IPC command `get_backend_config`
 *   to obtain the ephemeral loopback URL and 256-bit per-launch session token.
 * - Inside browser Dev Mode (Vite): falls back to VITE_API_BASE_URL / 127.0.0.1:8765.
 */

export interface BackendConfig {
  baseUrl: string;
  token: string | null;
  mode: "tauri" | "browser-dev";
}

interface TauriInternals {
  invoke: <T>(cmd: string, args?: Record<string, unknown>) => Promise<T>;
}

declare global {
  interface Window {
    __TAURI_INTERNALS__?: TauriInternals;
  }
}

export async function resolveBackendConfig(): Promise<BackendConfig> {
  if (typeof window !== "undefined" && window.__TAURI_INTERNALS__?.invoke) {
    const cfg = await window.__TAURI_INTERNALS__.invoke<{
      baseUrl: string;
      token: string | null;
    }>("get_backend_config");
    return {
      baseUrl: cfg.baseUrl.replace(/\/+$/, ""),
      token: cfg.token,
      mode: "tauri",
    };
  }

  const envBase = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://127.0.0.1:8765";
  const envToken = (import.meta.env.VITE_ORBITO_AUTH_TOKEN as string | undefined) ?? null;

  return {
    baseUrl: envBase.replace(/\/+$/, ""),
    token: envToken && envToken.trim().length > 0 ? envToken.trim() : null,
    mode: "browser-dev",
  };
}
