import { Navigate, useLocation } from "react-router-dom";

/** M4 route aliases (docs/plan/v3/22-ux-spec.md §2). */
export function LibraryRedirect() {
  const { pathname, search, hash } = useLocation();
  const target = pathname.replace(/^\/library/, "/vault") + search + hash;
  return <Navigate to={target} replace />;
}

export function ActivityRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={`/jobs${search}${hash}`} replace />;
}

export function ActivityScheduleRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={`/schedule${search}${hash}`} replace />;
}
