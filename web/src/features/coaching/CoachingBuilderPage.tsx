import {
  Button,
  FormControl,
  Input,
  Label,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Stack,
  Textarea,
  Typography,
} from "@adsk/weave-shadcn";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  coachingDeckExportUrl,
  fetchCoachingDeck,
  fetchCoachingTemplates,
  fetchPostmanCollections,
  saveCoachingDeck,
  uploadCoachingTemplate,
  previewCoachingOutline,
  type CoachingSlide,
} from "@/api/endpoints";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useFeatures } from "@/hooks/useFeatures";

const DEFAULT_PAGE_IDS = "";

export default function CoachingBuilderPage() {
  const { id } = useParams();
  const deckId = id && id !== "new" ? Number(id) : null;
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const features = useFeatures();
  useDocumentTitle(deckId ? "Edit coaching deck" : "New coaching deck");

  const [name, setName] = useState("API coaching deck");
  const [goal, setGoal] = useState("Walk through selected operations using synced documentation.");
  const [pageIdsText, setPageIdsText] = useState(DEFAULT_PAGE_IDS);
  const NONE = "__none__";
  const [collectionId, setCollectionId] = useState<string>(NONE);
  const [templateId, setTemplateId] = useState<string>(NONE);
  const [outline, setOutline] = useState<CoachingSlide[]>([]);
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);

  const deck = useQuery({
    queryKey: ["coaching-deck", deckId],
    queryFn: () => fetchCoachingDeck(deckId!),
    enabled: features.coaching_decks && deckId != null && !Number.isNaN(deckId),
  });

  const templates = useQuery({
    queryKey: ["coaching-templates"],
    queryFn: fetchCoachingTemplates,
    enabled: features.coaching_decks,
  });

  const collections = useQuery({
    queryKey: ["postman-collections"],
    queryFn: fetchPostmanCollections,
    enabled: features.coaching_decks,
  });

  useEffect(() => {
    const payload = deck.data?.deck;
    if (!payload) return;
    setName(payload.name);
    setGoal(payload.brief.goal);
    setPageIdsText(payload.brief.page_ids.join("\n"));
    setCollectionId(payload.brief.postman_collection_id?.toString() ?? NONE);
    setTemplateId(payload.template_profile_id?.toString() ?? NONE);
    setOutline(payload.outline);
  }, [deck.data]);

  const pageIds = pageIdsText
    .split(/[\n,]+/)
    .map((s) => s.trim())
    .filter(Boolean);

  const brief = useMemo(
    () => ({
      audience: "API developers",
      learner_level: "intermediate",
      goal,
      session_minutes: 60,
      language: "en",
      detail: "standard",
      page_ids: pageIds,
      postman_collection_id: collectionId !== NONE ? Number(collectionId) : null,
      source_id: "",
    }),
    [goal, pageIds, collectionId],
  );

  const preview = useMutation({
    mutationFn: () => previewCoachingOutline({ brief }),
    onSuccess: (data) => {
      setOutline(data.outline);
      setError("");
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Outline failed."),
  });

  const save = useMutation({
    mutationFn: () =>
      saveCoachingDeck({
        name,
        brief,
        outline,
        template_profile_id: templateId !== NONE ? Number(templateId) : null,
        deck_id: deckId,
      }),
    onSuccess: (data) => {
      setError("");
      void queryClient.invalidateQueries({ queryKey: ["coaching-decks"] });
      if (!deckId) navigate(`/coaching/${data.deck.id}`, { replace: true });
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Save failed."),
  });

  const onTemplateUpload = async (file: File | null) => {
    if (!file) return;
    setUploading(true);
    setError("");
    try {
      await uploadCoachingTemplate(file, file.name.replace(/\.[^.]+$/, ""));
      void queryClient.invalidateQueries({ queryKey: ["coaching-templates"] });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  if (!features.coaching_decks) {
    return (
      <PageFrame title="Coaching deck">
        <PageBlock>
          <Typography variant="body">Enable Coaching decks in Settings → Sync &amp; features.</Typography>
        </PageBlock>
      </PageFrame>
    );
  }

  const exportUrl = deckId ? coachingDeckExportUrl(deckId, "pptx") : "";
  const zipUrl = deckId ? coachingDeckExportUrl(deckId, "zip") : "";

  return (
    <PageFrame
      title={deckId ? "Edit coaching deck" : "New coaching deck"}
      description="Pick endpoints, upload a .pptx/.potx template, preview source-grounded slides, then export."
    >
      <PageBlock>
        <StateBoundary isLoading={Boolean(deckId && deck.isLoading)} error={deck.error}>
          <Stack gap="lg">
            {error ? (
              <Typography variant="body" className="text-destructive">
                {error}
              </Typography>
            ) : null}
            <FormControl>
              <Label htmlFor="deck-name">Deck name</Label>
              <Input id="deck-name" value={name} onChange={(e) => setName(e.target.value)} />
            </FormControl>
            <FormControl>
              <Label htmlFor="deck-goal">Goal</Label>
              <Textarea id="deck-goal" value={goal} onChange={(e) => setGoal(e.target.value)} rows={3} />
            </FormControl>
            <FormControl>
              <Label htmlFor="deck-pages">Endpoint page IDs (one per line)</Label>
              <Textarea
                id="deck-pages"
                value={pageIdsText}
                onChange={(e) => setPageIdsText(e.target.value)}
                rows={5}
                placeholder="Use IDs from Postman builder or the registry"
              />
            </FormControl>
            <FormControl>
              <Label>Postman collection (optional)</Label>
              <Select value={collectionId} onValueChange={setCollectionId}>
                <SelectTrigger>
                  <SelectValue placeholder="None" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>None</SelectItem>
                  {(collections.data?.items ?? []).map((c) => (
                    <SelectItem key={c.id} value={String(c.id)}>
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </FormControl>
            <FormControl>
              <Label>Template profile</Label>
              <Stack gap="sm">
                <Select value={templateId} onValueChange={setTemplateId}>
                  <SelectTrigger>
                    <SelectValue placeholder="Choose template" />
                  </SelectTrigger>
                  <SelectContent>
                    {(templates.data?.items ?? []).map((t) => (
                      <SelectItem key={t.id} value={String(t.id)}>
                        {t.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Input
                  type="file"
                  accept=".pptx,.potx,.zip"
                  disabled={uploading}
                  onChange={(e) => void onTemplateUpload(e.target.files?.[0] ?? null)}
                />
              </Stack>
            </FormControl>
            <Stack direction="row" gap="sm">
              <Button variant="outline" onClick={() => void preview.mutate()} disabled={preview.isPending || !pageIds.length}>
                Preview outline
              </Button>
              <Button variant="solid" onClick={() => void save.mutate()} disabled={save.isPending || !pageIds.length}>
                Save deck
              </Button>
              {deckId && templateId !== NONE ? (
                <Stack direction="row" gap="sm">
                  <a className="text-sm underline self-center" href={exportUrl}>
                    Download PPTX
                  </a>
                  <a className="text-sm underline self-center" href={zipUrl}>
                    Download ZIP bundle
                  </a>
                </Stack>
              ) : null}
            </Stack>
            {outline.length > 0 ? (
              <Stack gap="sm">
                <Typography variant="headline">Outline ({outline.length} slides)</Typography>
                <ul className="list-disc pl-6 space-y-1 text-sm">
                  {outline.map((slide, i) => (
                    <li key={`${slide.role}-${i}`}>
                      <strong>{slide.title}</strong>
                      {slide.gap ? " — gap flagged" : null}
                    </li>
                  ))}
                </ul>
              </Stack>
            ) : null}
          </Stack>
        </StateBoundary>
      </PageBlock>
    </PageFrame>
  );
}