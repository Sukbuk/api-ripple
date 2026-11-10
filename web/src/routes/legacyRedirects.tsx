import { Navigate, useLocation } from "react-router-dom";

function mergeTab(search: string, tab: string): string {
  const params = new URLSearchParams(search.startsWith("?") ? search.slice(1) : search);
  params.set("tab", tab);
  const qs = params.toString();
  return qs ? `?${qs}` : `?tab=${tab}`;
}

/** Legacy `/inbox` → Today Feed tab. */
export function InboxRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={`/${mergeTab(search, "feed")}${hash}`} replace />;
}

/** Legacy `/changes` → Today History tab (query preserved). */
export function ChangesRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={`/${mergeTab(search, "history")}${hash}`} replace />;
}

/** Legacy `/vault/*` → `/library/*` (primary workspace route). */
export function VaultRedirect() {
  const { pathname, search, hash } = useLocation();
  const target = pathname.replace(/^\/vault/, "/library") + search + hash;
  return <Navigate to={target} replace />;
}

/** Legacy domains hub → Sources. */
export function DomainsRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={`/sources${search}${hash}`} replace />;
}

export function RunsRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={`/sources${search}${hash}`} replace />;
}

export function ScheduleRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={`/sources${search}${hash}`} replace />;
}

export function JobsRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={`/sources${search}${hash}`} replace />;
}

/** `/graph` and friends moved under `/explore`; the query string and hash are kept. */
export function ExploreRedirect({ to }: { to: string }) {
  const { search, hash } = useLocation();
  return <Navigate to={`${to}${search}${hash}`} replace />;
}

export function ActivityRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={`/sources${search}${hash}`} replace />;
}

export function ActivityScheduleRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={`/sources${search}${hash}`} replace />;
}
