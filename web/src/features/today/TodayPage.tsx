import { Button, Tabs, TabsContent, TabsList, TabsTrigger } from "@adsk/weave-shadcn";
import { useSearchParams } from "react-router-dom";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useJobAction } from "@/jobs/useJobAction";
import { useActiveJob } from "@/jobs/useActiveJob";
import OverviewDashboard from "@/features/overview/OverviewDashboard";
import InboxWorkspace from "@/features/inbox/InboxWorkspace";
import BriefBuilderPanel from "@/features/brief/BriefBuilderPanel";
import TodayHistoryPanel from "@/features/today/TodayHistoryPanel";

export default function TodayPage() {
  useDocumentTitle("Today");
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "history" ? "history" : "feed";
  const deepLinkChange = params.get("change");
  const briefSeed = deepLinkChange && /^\d+$/.test(deepLinkChange) ? [Number(deepLinkChange)] : [];
  const syncJob = useJobAction("sync");
  const active = useActiveJob();
  const running =
    active && (active.status === "running" || active.status === "queued");

  const setTab = (next: "feed" | "history") => {
    const merged = new URLSearchParams(params);
    if (next === "feed") merged.delete("tab");
    else merged.set("tab", "history");
    setParams(merged);
  };

  return (
    <PageFrame
      title="Today"
      description="What needs attention, sync health, and your review queue."
      actions={(
        <Button
          variant="solid"
          onClick={() => void syncJob.start()}
          disabled={syncJob.isStarting || Boolean(running)}
          aria-busy={syncJob.isStarting}
        >
          Run sync
        </Button>
      )}
    >
      <div className="flex min-h-0 flex-1 flex-col gap-4">
        <OverviewDashboard embedded />
        <BriefBuilderPanel defaultChangeIds={briefSeed} />
        <PageBlock grow scroll={false}>
          <Tabs value={tab} onValueChange={(v) => setTab(v === "history" ? "history" : "feed")}>
            <TabsList aria-label="Today views">
              <TabsTrigger value="feed">Feed</TabsTrigger>
              <TabsTrigger value="history">History</TabsTrigger>
            </TabsList>
            <TabsContent value="feed" className="mt-3 flex min-h-0 flex-1 flex-col">
              <InboxWorkspace embedded />
            </TabsContent>
            <TabsContent value="history" className="mt-3 flex min-h-0 flex-1 flex-col">
              <TodayHistoryPanel />
            </TabsContent>
          </Tabs>
        </PageBlock>
      </div>
    </PageFrame>
  );
}
