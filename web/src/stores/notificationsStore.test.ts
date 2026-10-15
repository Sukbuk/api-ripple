import { beforeEach, describe, expect, it } from "vitest";
import { useNotificationsStore } from "@/stores/notificationsStore";

const store = () => useNotificationsStore.getState();

describe("notificationsStore", () => {
  beforeEach(() => store().clearAll());

  it("adds newest first and replaces entries with the same id", () => {
    store().push({ id: "a", title: "First", severity: "info" });
    store().push({ id: "b", title: "Second", severity: "info" });
    store().push({ id: "a", title: "First again", severity: "warning" });

    expect(store().items.map((n) => [n.id, n.title])).toEqual([
      ["a", "First again"],
      ["b", "Second"],
    ]);
    expect(store().items[0].read).toBe(false);
  });

  it("marks read, dismisses, and caps history", () => {
    for (let i = 0; i < 60; i++) store().push({ id: `n${i}`, title: `${i}`, severity: "info" });
    expect(store().items).toHaveLength(50);

    store().markRead("n59");
    expect(store().items[0].read).toBe(true);
    store().markAllRead();
    expect(store().items.every((n) => n.read)).toBe(true);
    store().dismiss("n59");
    expect(store().items.find((n) => n.id === "n59")).toBeUndefined();
  });
});
