import { Button, Stack, Typography } from "@adsk/weave-shadcn";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ApiError } from "@/api/client";
import {
  createPostmanCollection,
  fetchPostmanCollection,
  previewPostman,
  updatePostmanCollection,
  type PostmanSpec,
} from "@/api/endpoints";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useBreadcrumbs } from "@/layout/breadcrumbs";
import EndpointsStep from "./EndpointsStep";
import ReviewStep from "./ReviewStep";
import SettingsStep from "./SettingsStep";
import {
  EMPTY_DRAFT,
  STEPS,
  STEP_LABELS,
  fromSaved,
  furthestStep,
  parseStep,
  stepProblem,
  toSpec,
  type Draft,
  type Step,
} from "./postmanModel";

function useDebounced<T>(value: T, ms: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return debounced;
}

/** The server's list of problems when it has one, else its message. */
function problemsOf(error: unknown): string[] {
  if (error instanceof ApiError) {
    const detail = error.detail as { problems?: unknown } | undefined;
    if (detail && Array.isArray(detail.problems)) return detail.problems.map(String);
    return [error.message];
  }
  return error instanceof Error ? [error.message] : [];
}

export default function PostmanBuilderPage() {
  const { id } = useParams();
  const routeId = id ? Number(id) : null;
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const headingRef = useRef<HTMLSpanElement>(null);

  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  const [loadedId, setLoadedId] = useState<number | null>(null);
  const [savedJson, setSavedJson] = useState<string | null>(null);
  const [saveError, setSaveError] = useState("");

  const saved = useQuery({
    queryKey: ["postman-collection", routeId],
    queryFn: () => fetchPostmanCollection(routeId as number),
    enabled: routeId !== null,
  });
  const ready = routeId === null || loadedId === routeId;
  useEffect(() => {
    if (saved.data && routeId !== null && loadedId !== routeId) {
      const loaded = fromSaved(saved.data);
      setDraft(loaded);
      setSavedJson(JSON.stringify(toSpec(loaded)));
      setLoadedId(routeId);
    }
  }, [saved.data, routeId, loadedId]);

  const spec = useMemo(() => toSpec(draft), [draft]);
  const specJson = JSON.stringify(spec);
  const dirty = savedJson === null ? draft.items.length > 0 : specJson !== savedJson;
  const patch = (changes: Partial<Draft>) => setDraft((d) => ({ ...d, ...changes }));

  // A link cannot skip a step the draft has not earned.
  const limit = furthestStep(draft);
  const requested = parseStep(params.get("step"));
  const step: Step = STEPS.indexOf(requested) <= STEPS.indexOf(limit) ? requested : limit;
  const stepIndex = STEPS.indexOf(step);
  const problem = stepProblem(step, draft);
  const setStep = (next: Step) =>
    setParams(
      (prev) => {
        const n = new URLSearchParams(prev);
        n.set("step", next);
        return n;
      },
      { replace: false },
    );

  useDocumentTitle(routeId === null ? "New Postman collection" : "Edit Postman collection");
  useBreadcrumbs([
    { label: "Postman collections", to: "/postman" },
    { label: routeId === null ? "New collection" : saved.data?.name || "Collection" },
  ]);
  useEffect(() => headingRef.current?.focus(), [step]);
  useEffect(() => {
    if (!dirty) return;
    const guard = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, [dirty]);

  const debouncedJson = useDebounced(specJson, 400);
  const canPreview = ready && draft.items.length > 0 && draft.name.trim() !== "" && step !== "endpoints";
  const preview = useQuery({
    queryKey: ["postman-preview", debouncedJson, routeId],
    queryFn: () => previewPostman(JSON.parse(debouncedJson) as PostmanSpec, routeId),
    enabled: canPreview,
    retry: false,
    placeholderData: keepPreviousData,
  });
  const problems = preview.error ? problemsOf(preview.error) : [];
  const settling = specJson !== debouncedJson;

  const save = useMutation({
    mutationFn: () =>
      routeId === null ? createPostmanCollection(spec) : updatePostmanCollection(routeId, spec),
    onSuccess: (res) => {
      setSaveError("");
      queryClient.setQueryData(["postman-collection", res.id], res);
      void queryClient.invalidateQueries({ queryKey: ["postman-collections"] });
      if (routeId === null) {
        navigate(`/postman/${res.id}?step=review`, { replace: true });
        return;
      }
      const next = fromSaved(res);
      setDraft(next);
      setSavedJson(JSON.stringify(toSpec(next)));
    },
    onError: (e) => setSaveError(e instanceof Error ? e.message : "The collection was not saved."),
  });

  const body = !ready ? null : step === "endpoints" ? (
    <EndpointsStep items={draft.items} onChange={(items) => patch({ items })} />
  ) : step === "settings" ? (
    <SettingsStep
      draft={draft}
      patch={patch}
      preview={preview.data}
      previewError={problems.join(" ")}
    />
  ) : (
    <ReviewStep
      preview={preview.data}
      loading={preview.isFetching || settling}
      problems={problems}
      savedId={routeId}
      dirty={dirty}
      saving={save.isPending}
      saveError={saveError}
      onSave={() => save.mutate()}
    />
  );

  return (
    <PageFrame
      title={routeId === null ? "New Postman collection" : "Edit Postman collection"}
      description="Choose endpoints, name the collection, check the variables, then download it with its environment."
    >
      <nav aria-label="Steps">
        <ol className="flex flex-wrap gap-4">
          {STEPS.map((s, i) => (
            <li
              key={s}
              aria-current={s === step ? "step" : undefined}
              className={s === step ? "font-semibold" : "text-[var(--foreground-muted)]"}
            >
              {i + 1}. {STEP_LABELS[s]}
            </li>
          ))}
        </ol>
      </nav>

      <PageBlock>
        <StateBoundary
          isLoading={routeId !== null && !ready && saved.isLoading}
          error={routeId !== null && !ready ? saved.error : null}
          onRetry={() => void saved.refetch()}
        >
          <Stack gap="md">
            <Typography variant="title" as="h2">
              <span ref={headingRef} tabIndex={-1} className="outline-none">
                {STEP_LABELS[step]}
              </span>
            </Typography>
            {body}
            {problem && step !== "review" ? (
              <Typography variant="body" role="status" className="text-[var(--foreground-muted)]">
                {problem}
              </Typography>
            ) : null}
            <Stack direction="row" gap="sm">
              {stepIndex > 0 ? (
                <Button variant="outline" onClick={() => setStep(STEPS[stepIndex - 1]!)}>
                  Back
                </Button>
              ) : null}
              {stepIndex < STEPS.length - 1 ? (
                <Button
                  variant="solid"
                  disabled={problem !== null}
                  onClick={() => setStep(STEPS[stepIndex + 1]!)}
                >
                  Next
                </Button>
              ) : null}
            </Stack>
          </Stack>
        </StateBoundary>
      </PageBlock>
    </PageFrame>
  );
}
