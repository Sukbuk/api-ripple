import { useEffect } from "react";

const APP_NAME = "TAS Sync";

export function useDocumentTitle(title: string): void {
  useEffect(() => {
    const trimmed = title.trim();
    document.title = trimmed ? `${trimmed} · ${APP_NAME}` : APP_NAME;
    return () => {
      document.title = APP_NAME;
    };
  }, [title]);
}
