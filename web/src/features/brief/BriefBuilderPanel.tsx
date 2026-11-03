import { Button, Input, Stack, Textarea, Typography } from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { ApiError, api, postJson } from "@/api/client";
import { FormSection, SectionHeader } from "@/components/layout";
import { appNotify } from "@/lib/notifyApp";

type BriefBuilderPanelProps = {
  defaultChangeIds?: number[];
};

export default function BriefBuilderPanel({ defaultChangeIds = [] }: BriefBuilderPanelProps) {
  const [title, setTitle] = useState("Change brief");
  const [idsText, setIdsText] = useState(defaultChangeIds.join(", "));
  const [markdown, setMarkdown] = useState("");

  useEffect(() => {
    if (defaultChangeIds.length) {
      setIdsText(defaultChangeIds.join(", "));
    }
  }, [defaultChangeIds]);

  const { data: aiStatus } = useQuery({
    queryKey: ["ai-status"],
    queryFn: () =>
      api<{ available?: boolean; feature_ai?: boolean; key_set?: boolean }>("/api/ai/status"),
  });

  const changeIds = useMemo(() => {
    return idsText
      .split(/[,\s]+/)
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isFinite(n) && n > 0);
  }, [idsText]);

  const generateOffline = async () => {
    if (!changeIds.length) {
      appNotify({ variant: "error", title: "Add at least one change id" });
      return;
    }
    try {
      const res = await fetch("/api/briefs", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ change_ids: changeIds, title }),
      });
      if (!res.ok) throw new ApiError(res.status, await res.text());
      setMarkdown(await res.text());
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Brief failed";
      appNotify({ variant: "error", title: "Could not build brief", description: msg });
    }
  };

  const generateDraft = async () => {
    if (!changeIds.length) {
      appNotify({ variant: "error", title: "Add at least one change id" });
      return;
    }
    try {
      const res = await postJson<{ markdown?: string }>("/api/ai/draft-brief", {
        change_ids: changeIds,
        title,
      });
      setMarkdown(res.markdown ?? "");
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Draft failed";
      appNotify({ variant: "error", title: "Could not generate draft", description: msg });
    }
  };

  const aiReady = Boolean(aiStatus?.available);

  return (
    <Stack gap="md" className="rounded-md border border-[var(--border)] p-4">
      <SectionHeader
        title="Brief builder"
        description="Combine stored changes into one Markdown brief. AI drafting is optional and never changes risk labels."
      />
      <FormSection label="Title">
        <Input value={title} onChange={(e) => setTitle(e.target.value)} />
      </FormSection>
      <FormSection label="Change ids" description="Comma-separated change row ids from the feed.">
        <Input value={idsText} onChange={(e) => setIdsText(e.target.value)} />
      </FormSection>
      <Stack direction="row" gap="sm" className="flex-wrap">
        <Button variant="outline" onClick={() => void generateOffline()}>
          Build offline brief
        </Button>
        <Button variant="solid" disabled={!aiReady} onClick={() => void generateDraft()}>
          Generate draft
        </Button>
      </Stack>
      {!aiReady ? (
        <Typography variant="caption" className="text-[var(--foreground-muted)]">
          Enable AI in Settings and set APIRIPPLE_ANTHROPIC_API_KEY to use Generate draft.
        </Typography>
      ) : null}
      {markdown ? (
        <Textarea readOnly value={markdown} rows={16} className="font-mono text-sm" aria-label="Brief output" />
      ) : null}
    </Stack>
  );
}
