import PageFrame, { PageBlock } from "@/components/PageFrame";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import GlobalScheduleEditor from "@/features/schedule/GlobalScheduleEditor";

export default function SchedulePage() {
  useDocumentTitle("Schedule");
  return (
    <PageFrame
      title="Global schedule"
      description="Default timer for enabled sources that do not override the schedule."
    >
      <PageBlock className="w-full max-w-2xl">
        <GlobalScheduleEditor />
      </PageBlock>
    </PageFrame>
  );
}
