import {
  Badge,
  Button,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Timestamp,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type MouseEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { ApiError, api, postEmpty } from "@/api/client";
import JobDetailSheet from "@/components/JobDetailSheet";
import { EmptyStatePanel } from "@/components/layout";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { appNotify } from "@/lib/notifyApp";
import { jobKindLabel, jobPhaseLabel, formatJobProgress } from "@/jobs/jobLabels";
import { setOpenJobDetailId } from "@/jobs/jobToastBridge";
import type { ActiveJob } from "@/jobs/jobEventsStore";

export default function JobsPage() {
  useDocumentTitle("Jobs");
  const [searchParams, setSearchParams] = useSearchParams();
  const jobParam = searchParams.get("job");
  const selectedId = jobParam ? Number(jobParam) : null;
  const [statusFilter, setStatusFilter] = useState<string>("all");

  const queryPath = useMemo(() => {
    const base = "/api/jobs?limit=50";
    if (statusFilter === "all") return base;
    return `${base}&status=${encodeURIComponent(statusFilter)}`;
  }, [statusFilter]);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["jobs", statusFilter],
    queryFn: () => api<ActiveJob[]>(queryPath),
    refetchInterval: 3000,
  });

  useEffect(() => {
    setOpenJobDetailId(selectedId && Number.isFinite(selectedId) ? selectedId : undefined);
    return () => setOpenJobDetailId(undefined);
  }, [selectedId]);

  const cancel = async (id: number) => {
    try {
      await postEmpty(`/api/jobs/${id}/cancel`);
      void refetch();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Cancel failed";
      appNotify({ variant: "error", title: "Cancel failed", description: msg });
    }
  };

  const openJob = (id: number) => {
    setSearchParams({ job: String(id) });
  };

  const closeJob = () => {
    setSearchParams({});
  };

  return (
    <>
      <PageFrame
        title="Jobs"
        description="Background tasks for sync, graph rebuild, Neo4j publish, and exports."
        actions={(
          <Select value={statusFilter} onValueChange={setStatusFilter}>
            <SelectTrigger className="w-40" aria-label="Filter by status">
              <SelectValue placeholder="Status" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All statuses</SelectItem>
              <SelectItem value="running">Running</SelectItem>
              <SelectItem value="queued">Queued</SelectItem>
              <SelectItem value="completed">Completed</SelectItem>
              <SelectItem value="partial">Partial</SelectItem>
              <SelectItem value="failed">Failed</SelectItem>
              <SelectItem value="cancelled">Cancelled</SelectItem>
            </SelectContent>
          </Select>
        )}
      >
      <PageBlock grow>
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        {(data ?? []).length === 0 ? (
          <EmptyStatePanel title="No jobs yet" description="Run a sync from the sidebar to enqueue background work." />
        ) : (
        <Table className="w-full">
          <TableHeader>
            <TableRow>
              <TableHead>ID</TableHead>
              <TableHead>Kind</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Phase</TableHead>
              <TableHead>Progress</TableHead>
              <TableHead>Started</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {(data ?? []).map((j) => (
              <TableRow
                key={j.id}
                className="cursor-pointer"
                onClick={() => openJob(j.id)}
              >
                <TableCell>{j.id}</TableCell>
                <TableCell>{jobKindLabel(j.kind)}</TableCell>
                <TableCell>
                  <Badge variant="outline">{j.status}</Badge>
                </TableCell>
                <TableCell>{jobPhaseLabel(j.phase_key)}</TableCell>
                <TableCell>{formatJobProgress(j.progress) || j.message || "—"}</TableCell>
                <TableCell>
                  {j.started_at ? <Timestamp date={j.started_at} /> : "—"}
                </TableCell>
                <TableCell onClick={(e: MouseEvent) => e.stopPropagation()}>
                  {(j.status === "running" || j.status === "queued") && (
                    <Button size="sm" variant="outline" onClick={() => void cancel(j.id)}>
                      Cancel
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        )}
      </StateBoundary>
      </PageBlock>
      </PageFrame>

      <JobDetailSheet
        jobId={selectedId && Number.isFinite(selectedId) ? selectedId : null}
        open={selectedId != null && Number.isFinite(selectedId)}
        onOpenChange={(open) => {
          if (!open) closeJob();
        }}
        onClosed={closeJob}
      />
    </>
  );
}
