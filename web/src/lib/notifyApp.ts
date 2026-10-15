import { notify as weaveNotify } from "@adsk/weave-shadcn";
import { useNotificationsStore } from "@/stores/notificationsStore";

export type AppNotifyOptions = {
  variant?: "info" | "success" | "warning" | "error";
  title: string;
  description?: string;
  duration?: number;
  action?: { label: string; onClick: () => void };
  /** Stable id: a later call with the same id replaces the toast and flyout entry. */
  id?: string;
  /** Set false for transient toasts that should not appear in the notification flyout. */
  record?: boolean;
};

let seq = 0;

/** Object-style notifications (weave only exposes string helpers). */
export function appNotify(opts: AppNotifyOptions): string {
  const id = opts.id ?? `n-${Date.now()}-${++seq}`;
  const variant = opts.variant ?? "info";
  const toastOpts = {
    id,
    description: opts.description,
    duration: opts.duration,
    action: opts.action
      ? { label: opts.action.label, onClick: opts.action.onClick }
      : undefined,
  };

  if (opts.record !== false) {
    useNotificationsStore.getState().push({
      id,
      title: opts.title,
      description: opts.description,
      severity: variant,
      onClick: opts.action?.onClick,
    });
  }

  if (variant === "success") {
    weaveNotify.success(opts.title, toastOpts);
  } else if (variant === "error") {
    weaveNotify.error(opts.title, toastOpts);
  } else if (variant === "warning") {
    weaveNotify.warning(opts.title, toastOpts);
  } else {
    weaveNotify.info(opts.title, toastOpts);
  }
  return id;
}

export function dismissAppNotify(id: string): void {
  weaveNotify.dismiss(id);
}
