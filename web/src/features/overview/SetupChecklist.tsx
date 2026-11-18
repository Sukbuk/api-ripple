import { STORAGE_KEYS } from "@/brand";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Stack,
  Stepper,
  StepperPanel,
  Typography,
} from "@adsk/weave-shadcn";
import { Link } from "react-router-dom";
import { useJobAction } from "@/jobs/useJobAction";

const STORAGE_KEY = STORAGE_KEYS.onboardingDismissed.key;

type SetupChecklistProps = {
  vaultDir?: string;
  hasCompletedSync: boolean;
  onDismiss?: () => void;
};

export function isOnboardingDismissed(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

export function dismissOnboarding(): void {
  try {
    localStorage.setItem(STORAGE_KEY, "1");
  } catch {
    /* ignore */
  }
}

export function resetOnboardingDismissed(): void {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* ignore */
  }
}

export default function SetupChecklist({
  vaultDir,
  hasCompletedSync,
  onDismiss,
}: SetupChecklistProps) {
  const syncJob = useJobAction("sync");

  if (hasCompletedSync || isOnboardingDismissed()) return null;

  const steps = [
    {
      id: "sources",
      title: "Choose sources",
      content: (
        <Stack gap="sm">
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            Enable the APS doc sources you want to track. ACC, Data Management, and Model Derivative are good defaults.
          </Typography>
          <Button variant="outline" size="sm" asChild>
            <Link to="/sources">Open sources</Link>
          </Button>
        </Stack>
      ),
    },
    {
      id: "url",
      title: "Add an API from a URL",
      content: (
        <Stack gap="sm">
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            Paste any APS docs portal URL to preview scope, sync once, or add a scoped source.
          </Typography>
          <Button variant="outline" size="sm" asChild>
            <Link to="/sources">Add from URL</Link>
          </Button>
        </Stack>
      ),
    },
    {
      id: "vault",
      title: "Check vault location",
      content: (
        <Stack gap="sm">
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            Synced Markdown is stored locally{vaultDir ? ` at ${vaultDir}` : ""}. Open the folder in Obsidian when ready.
          </Typography>
          <Button variant="outline" size="sm" asChild>
            <Link to="/settings#vault">Change vault path</Link>
          </Button>
        </Stack>
      ),
    },
    {
      id: "sync",
      title: "Run first sync",
      content: (
        <Stack gap="sm">
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            First run typically takes 10–20 minutes for a few sources. Progress appears in the job tray.
          </Typography>
          <Button
            variant="solid"
            size="sm"
            onClick={() => void syncJob.start()}
            disabled={syncJob.isStarting}
            aria-busy={syncJob.isStarting}
          >
            Run sync
          </Button>
        </Stack>
      ),
    },
    {
      id: "schedule",
      title: "Weekly schedule",
      content: (
        <Stack gap="sm">
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            New workspaces default to a weekly automatic sync. Adjust timing or turn it off in Settings.
          </Typography>
          <Button variant="outline" size="sm" asChild>
            <Link to="/settings#schedule">Open schedule</Link>
          </Button>
        </Stack>
      ),
    },
    {
      id: "explore",
      title: "Explore (optional)",
      content: (
        <Stack gap="sm">
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            Rebuild the knowledge graph after sync. Neo4j is optional for Cypher — skip if you only need the vault.
          </Typography>
          <Button variant="outline" size="sm" asChild>
            <Link to="/explore/graph">Open graph explorer</Link>
          </Button>
        </Stack>
      ),
    },
  ];

  return (
    <Card className="w-full border-[var(--border)]">
      <CardHeader className="flex flex-row items-center justify-between gap-2">
        <CardTitle>Get started</CardTitle>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            dismissOnboarding();
            onDismiss?.();
          }}
        >
          Dismiss
        </Button>
      </CardHeader>
      <CardContent>
        <Stepper steps={steps.map((s) => ({ id: s.id, label: s.title }))} defaultStep={0}>
          {(ctx: { activeStep: number }) => (
            <StepperPanel activeStep={ctx.activeStep}>
              {steps.map((s) => (
                <div key={s.id}>{s.content}</div>
              ))}
            </StepperPanel>
          )}
        </Stepper>
      </CardContent>
    </Card>
  );
}
