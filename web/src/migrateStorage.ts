import { STORAGE_KEYS } from "@/brand";

/**
 * Copy values stored under the pre-APIRipple keys to the new keys (BR-10).
 * Old keys are left in place for one release so a downgrade keeps working.
 * Import this module first in main.tsx: persisted stores read storage when they are created.
 */
export function migrateStorageKeys(storage?: Storage): void {
  try {
    storage ??= localStorage;
    for (const { key, legacy } of Object.values(STORAGE_KEYS)) {
      if (storage.getItem(key) !== null) continue;
      const old = storage.getItem(legacy);
      if (old !== null) storage.setItem(key, old);
    }
  } catch {
    /* storage unavailable (private mode); nothing to migrate */
  }
}

migrateStorageKeys();
