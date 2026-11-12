import { Button, Stack, Textarea, Typography } from "@adsk/weave-shadcn";
import { useState } from "react";
import { ApiError, postJson } from "@/api/client";
import { FormSection, SectionHeader } from "@/components/layout";
import { appNotify } from "@/lib/notifyApp";
import { useAiStatus } from "@/features/ai/useAiStatus";

export default function AskVaultPanel() {
  const { data: aiStatus } = useAiStatus();
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");

  const aiReady = Boolean(aiStatus?.available);

  const ask = async () => {
    const q = question.trim();
    if (!q) {
      appNotify({ variant: "error", title: "Enter a question" });
      return;
    }
    try {
      const res = await postJson<{ markdown?: string }>("/api/ai/ask-vault", { question: q });
      setAnswer(res.markdown ?? "");
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Ask failed";
      appNotify({ variant: "error", title: "Could not ask the vault", description: msg });
    }
  };

  return (
    <Stack gap="md" className="rounded-md border border-[var(--border)] p-4">
      <SectionHeader
        title="Ask the vault"
        description="AI answers from synced documentation only. Citations should appear in the answer."
      />
      <FormSection label="Question">
        <Textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          rows={3}
          aria-label="Vault question"
        />
      </FormSection>
      <Button variant="solid" disabled={!aiReady} onClick={() => void ask()}>
        Ask
      </Button>
      {!aiReady ? (
        <Typography variant="caption" className="text-[var(--foreground-muted)]">
          Enable AI, choose a provider, and acknowledge the disclosure in Settings.
        </Typography>
      ) : null}
      {answer ? (
        <Textarea readOnly value={answer} rows={12} className="font-mono text-sm" aria-label="Answer" />
      ) : null}
    </Stack>
  );
}
