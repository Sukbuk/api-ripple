import { useEffect, useRef } from "react";
import { appNotify } from "@/lib/notifyApp";
import { useJobEventsConnected } from "@/jobs/useActiveJob";

const TOAST_ID = "job-events-connection";
/** EventSource retries within ~3 s; only surface outages that outlast a retry. */
const GRACE_MS = 5000;

export function useConnectionToast(): void {
  const connected = useJobEventsConnected();
  const shown = useRef(false);

  useEffect(() => {
    if (connected) {
      if (shown.current) {
        shown.current = false;
        appNotify({
          id: TOAST_ID,
          variant: "success",
          title: "Live updates restored",
          duration: 3000,
          record: false,
        });
      }
      return;
    }
    const timer = window.setTimeout(() => {
      shown.current = true;
      appNotify({
        id: TOAST_ID,
        variant: "warning",
        title: "Connection interrupted",
        description: "Live job updates are reconnecting. Running jobs continue on the server.",
        duration: Infinity,
      });
    }, GRACE_MS);
    return () => window.clearTimeout(timer);
  }, [connected]);
}
