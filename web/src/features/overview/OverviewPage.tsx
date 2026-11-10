import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import OverviewDashboard from "@/features/overview/OverviewDashboard";

export default function OverviewPage() {
  useDocumentTitle("Home");
  return <OverviewDashboard />;
}
