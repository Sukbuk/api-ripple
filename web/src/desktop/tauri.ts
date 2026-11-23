/** Desktop shell helpers (Tauri). No-op in the browser. */

export function isTauriShell(): boolean {
  if (typeof window === "undefined") return false;
  const w = window as Window & { __TAURI_INTERNALS__?: unknown; __TAURI__?: unknown };
  return Boolean(w.__TAURI_INTERNALS__ ?? w.__TAURI__);
}

/** Native folder picker when running inside the desktop app. */
export async function pickVaultDirectory(): Promise<string | null> {
  if (!isTauriShell()) return null;
  try {
    const { invoke } = await import("@tauri-apps/api/core");
    const picked = await invoke<string | null>("pick_vault_directory");
    return picked && picked.trim() ? picked : null;
  } catch {
    return null;
  }
}