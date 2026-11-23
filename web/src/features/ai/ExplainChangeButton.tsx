import { Button, Dialog, DialogContent, DialogHeader, DialogTitle, Textarea } from "@adsk/weave-shadcn";
import { useState } from "react";
import { ApiError, postJson } from "@/api/client";
import { appNotify } from "@/lib/notifyApp";
import { useAiStatus } from "@/features/ai/useAiStatus";

type Props = {
  changeId: number;
};

export default function ExplainChangeButton({ changeId }: Props) {
  const { data: aiStatus } = useAiStatus();
  const [open, setOpen] = useState(false);
  const [markdown, setMarkdown] = useState("");
  const [loading, setLoading] = useState(false);
  const aiReady = Boolean(aiStatus?.available);

  const explain = async () => {
    setLoading(true);
    try {
      const res = await postJson<{ markdown?: string }>("/api/ai/explain-change", {
        change_id: changeId,
      });
      setMarkdown(res.markdown ?? "");
      setOpen(true);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Explain failed";
      appNotify({ variant: "error", title: "Could not explain change", description: msg });
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <Button size="sm" variant="outline" disabled={!aiReady || loading} onClick={() => void explain()}>
        {loading ? "Explaining…" : "Explain (AI)"}
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>Change explanation (draft)</DialogTitle>
          </DialogHeader>
          <Textarea readOnly value={markdown} rows={16} className="font-mono text-sm" aria-label="Explanation" />
        </DialogContent>
      </Dialog>
    </>
  );
}
