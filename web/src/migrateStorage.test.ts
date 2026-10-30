import { describe, expect, it } from "vitest";
import { STORAGE_KEYS } from "@/brand";
import { migrateStorageKeys } from "./migrateStorage";

function memoryStorage(initial: Record<string, string> = {}): Storage {
  const data = new Map(Object.entries(initial));
  return {
    get length() {
      return data.size;
    },
    clear: () => data.clear(),
    getItem: (k) => data.get(k) ?? null,
    key: (i) => [...data.keys()][i] ?? null,
    removeItem: (k) => void data.delete(k),
    setItem: (k, v) => void data.set(k, String(v)),
  };
}

describe("migrateStorageKeys", () => {
  it("copies legacy values to the new keys and leaves the old ones", () => {
    const s = memoryStorage({ [STORAGE_KEYS.theme.legacy]: "dark-gray-medium" });
    migrateStorageKeys(s);
    expect(s.getItem(STORAGE_KEYS.theme.key)).toBe("dark-gray-medium");
    expect(s.getItem(STORAGE_KEYS.theme.legacy)).toBe("dark-gray-medium");
  });

  it("never overwrites a value already stored under the new key", () => {
    const s = memoryStorage({
      [STORAGE_KEYS.theme.legacy]: "old",
      [STORAGE_KEYS.theme.key]: "new",
    });
    migrateStorageKeys(s);
    expect(s.getItem(STORAGE_KEYS.theme.key)).toBe("new");
  });

  it("is a no-op when nothing is stored", () => {
    const s = memoryStorage();
    migrateStorageKeys(s);
    expect(s.length).toBe(0);
  });
});
