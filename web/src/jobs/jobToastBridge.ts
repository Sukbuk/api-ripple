type NavigateFn = (path: string) => void;

let navigateFn: NavigateFn | null = null;
let openJobId: number | undefined;

export function registerJobToastNavigation(navigate: NavigateFn): void {
  navigateFn = navigate;
}

export function setOpenJobDetailId(id: number | undefined): void {
  openJobId = id;
}

export function getJobToastContext(): {
  pathname: string;
  openJobId?: number;
  onViewJob: (id: number) => void;
  onViewChanges: () => void;
  onRetry: () => void;
} {
  return {
    pathname: window.location.pathname,
    openJobId,
    onViewJob: (id) => {
      if (navigateFn) navigateFn(`/jobs?job=${id}`);
      else window.location.assign(`/jobs?job=${id}`);
    },
    onViewChanges: () => {
      if (navigateFn) navigateFn("/changes");
      else window.location.assign("/changes");
    },
    onRetry: () => {
      if (navigateFn) navigateFn("/");
    },
  };
}
