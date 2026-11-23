import { describe, expect, it } from "vitest";
import { recordBannerInFlyout } from "@/lib/bannerFlyout";
import { useNotificationsStore } from "@/stores/notificationsStore";

describe("bannerFlyout", () => {
  it("pushes a flyout notification without a toast", () => {
    useNotificationsStore.getState().clearAll();
    recordBannerInFlyout({
      id: "banner-test",
      title: "Dismissed alert",
      description: "Still in the tray",
      severity: "warning",
    });
    const items = useNotificationsStore.getState().items;
    expect(items).toHaveLength(1);
    expect(items[0]?.title).toBe("Dismissed alert");
    expect(items[0]?.read).toBe(false);
  });
});
