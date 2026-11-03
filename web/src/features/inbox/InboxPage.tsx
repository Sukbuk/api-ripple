import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import InboxWorkspace from "@/features/inbox/InboxWorkspace";

export default function InboxPage() {
  useDocumentTitle("Inbox");
  return <InboxWorkspace />;
}
