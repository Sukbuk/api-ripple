import { notify as weaveNotify } from "@adsk/weave-shadcn";

export type AppNotifyOptions = {
  variant?: "info" | "success" | "warning" | "error";
  title: string;
  description?: string;
  duration?: number;
  action?: { label: string; onClick: () => void };
};

/** Object-style notifications (weave only exposes string helpers). */
export function appNotify(opts: AppNotifyOptions): void {
  const toastOpts = {
    description: opts.description,
    duration: opts.duration,
    action: opts.action
      ? { label: opts.action.label, onClick: opts.action.onClick }
      : undefined,
  };
  const variant = opts.variant ?? "info";
  if (variant === "success") {
    weaveNotify.success(opts.title, toastOpts);
    return;
  }
  if (variant === "error") {
    weaveNotify.error(opts.title, toastOpts);
    return;
  }
  if (variant === "warning") {
    weaveNotify.warning(opts.title, toastOpts);
    return;
  }
  weaveNotify.info(opts.title, toastOpts);
}
