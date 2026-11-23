import {
  Banner,
  type BannerProps,
} from "@adsk/weave-shadcn";
import { useEffect, useState, type ReactNode } from "react";
import {
  dismissOverviewAlert,
  isOverviewAlertDismissed,
} from "@/features/overview/overviewAlertDismiss";
import { recordBannerInFlyout } from "@/lib/bannerFlyout";
import type { AppNotificationSeverity } from "@/stores/notificationsStore";

type DismissibleBannerProps = Omit<BannerProps, "dismissible" | "onDismiss"> & {
  children: ReactNode;
  /** When set, dismissal is persisted in local storage (shared with overview alerts). */
  bannerKey?: string;
  /** When this value changes, a session-dismissed banner shows again. */
  resetKey?: string | number;
  /** Copy for the notification flyout when dismissed (default: on for warning/error). */
  notifyOnDismiss?: boolean;
  notifyTitle?: string;
  notifyDescription?: string;
  notifySeverity?: AppNotificationSeverity;
  onDismiss?: () => void;
};

function defaultNotifySeverity(variant: BannerProps["variant"]): AppNotificationSeverity {
  if (variant === "error") return "error";
  if (variant === "warning") return "warning";
  if (variant === "success") return "success";
  return "info";
}

/** Closable weave Banner; optional persist + notification flyout entry on dismiss. */
export default function DismissibleBanner({
  bannerKey,
  resetKey,
  notifyOnDismiss,
  notifyTitle,
  notifyDescription,
  notifySeverity,
  onDismiss,
  children,
  variant,
  ...bannerProps
}: DismissibleBannerProps) {
  const [sessionHidden, setSessionHidden] = useState(false);

  useEffect(() => {
    setSessionHidden(false);
  }, [resetKey]);

  const persistedHidden = bannerKey ? isOverviewAlertDismissed(bannerKey) : false;
  if (persistedHidden || sessionHidden) return null;

  const shouldNotify =
    notifyOnDismiss === false
      ? false
      : notifyOnDismiss === true ||
        Boolean(notifyTitle) ||
        variant === "warning" ||
        variant === "error";

  const handleDismiss = () => {
    if (bannerKey) {
      dismissOverviewAlert(bannerKey);
    } else {
      setSessionHidden(true);
    }
    if (shouldNotify && notifyTitle) {
      recordBannerInFlyout({
        id: bannerKey ? `banner-${bannerKey}` : `banner-${Date.now()}`,
        title: notifyTitle,
        description: notifyDescription,
        severity: notifySeverity ?? defaultNotifySeverity(variant),
      });
    }
    onDismiss?.();
  };

  return (
    <Banner variant={variant} dismissible onDismiss={handleDismiss} {...bannerProps}>
      {children}
    </Banner>
  );
}
