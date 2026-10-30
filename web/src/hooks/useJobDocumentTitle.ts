import { APP_NAME } from "@/brand";
import { useEffect } from "react";
import { useActiveJob } from "@/jobs/useActiveJob";


export function useJobDocumentTitle(baseTitle?: string): void {
  const active = useActiveJob();

  useEffect(() => {
    const pct = active?.progress?.pct;
    const running =
      active && (active.status === "running" || active.status === "queued");
    if (running && typeof pct === "number") {
      document.title = `(${Math.round(pct)}%) ${active.kind.replace(/_/g, " ")} · ${APP_NAME}`;
      return () => {
        document.title = baseTitle ? `${baseTitle} · ${APP_NAME}` : APP_NAME;
      };
    }
    if (baseTitle) {
      document.title = `${baseTitle} · ${APP_NAME}`;
    }
    return () => {
      document.title = APP_NAME;
    };
  }, [active, baseTitle]);
}
