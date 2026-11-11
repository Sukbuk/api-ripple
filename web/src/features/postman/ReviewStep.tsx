import {
  Badge,
  BannerDescription,
  BannerTitle,
  Button,
  Stack,
  Typography,
} from "@adsk/weave-shadcn";
import DismissibleBanner from "@/components/DismissibleBanner";
import type { PostmanPreview } from "@/api/endpoints";
import { postmanExportUrl } from "@/api/endpoints";
import { AUTH_MODE_LABELS, treeRows, type TreeNode } from "./postmanModel";

type Props = {
  preview: PostmanPreview | undefined;
  loading: boolean;
  problems: string[];
  savedId: number | null;
  dirty: boolean;
  saving: boolean;
  saveError: string;
  onSave: () => void;
};

export default function ReviewStep({
  preview,
  loading,
  problems,
  savedId,
  dirty,
  saving,
  saveError,
  onSave,
}: Props) {
  const ready = savedId !== null && !dirty;
  const summary = preview?.summary;
  return (
    <Stack gap="md">
      {problems.length > 0 ? (
        <DismissibleBanner
          variant="error"
          role="alert"
          resetKey={problems.join("\n")}
          notifyTitle="The collection cannot be built yet"
          notifyDescription={problems.join(" · ")}
        >
          <BannerTitle>The collection cannot be built yet</BannerTitle>
          <BannerDescription>
            <ul className="m-0 list-disc pl-5">
              {problems.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          </BannerDescription>
        </DismissibleBanner>
      ) : null}

      {loading && !preview ? (
        <Typography variant="body" role="status">
          Building the preview…
        </Typography>
      ) : null}

      {preview && summary ? (
        <>
          <Typography variant="body">
            {summary.requests} {summary.requests === 1 ? "request" : "requests"} in {summary.folders}{" "}
            {summary.folders === 1 ? "folder" : "folders"}. Authentication:{" "}
            {AUTH_MODE_LABELS[summary.auth_mode] ?? summary.auth_mode}.
          </Typography>
          {summary.scopes_3lo.length > 0 ? (
            <Typography variant="caption" className="block">
              User token scopes: {summary.scopes_3lo.join(" ")}
            </Typography>
          ) : null}
          {summary.scopes_2lo.length > 0 ? (
            <Typography variant="caption" className="block">
              App token scopes: {summary.scopes_2lo.join(" ")}
            </Typography>
          ) : null}

          {summary.chained.length > 0 ? (
            <section aria-label="IDs passed between requests">
              <Typography variant="title" as="h3">
                IDs passed between requests
              </Typography>
              <ul className="m-0 mt-2 list-disc pl-5">
                {summary.chained.map((c) => (
                  <li key={c.request}>
                    {c.request} sets <span className="font-mono">{c.variable}</span> when it is empty
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {preview.warnings.length > 0 ? (
            <DismissibleBanner
              variant="warning"
              role="status"
              resetKey={preview.warnings.join("\n")}
              notifyTitle="Check these before you use it"
              notifyDescription={preview.warnings.join(" · ")}
            >
              <BannerTitle>Check these before you use it</BannerTitle>
              <BannerDescription>
                <ul className="m-0 list-disc pl-5">
                  {preview.warnings.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              </BannerDescription>
            </DismissibleBanner>
          ) : null}

          <section aria-label="What the collection contains">
            <Typography variant="title" as="h3">
              Contents
            </Typography>
            <ul className="m-0 mt-2 list-none p-0">
              {treeRows(preview.collection.item as TreeNode[]).map((row, i) => (
                <li key={`${i}-${row.name}`} style={{ paddingLeft: `${row.depth * 1.25}rem` }}>
                  {row.method ? <Badge variant="outline">{row.method}</Badge> : null}{" "}
                  <span className={row.method ? "" : "font-medium"}>
                    {row.method ? "" : "Folder: "}
                    {row.name}
                  </span>
                </li>
              ))}
            </ul>
          </section>

          <details>
            <summary className="cursor-pointer">Show the files (read only)</summary>
            <Stack gap="sm" className="mt-2">
              <Typography variant="label">Collection</Typography>
              <pre className="max-h-96 overflow-auto rounded border border-[var(--border)] p-2 text-xs" tabIndex={0}>
                {JSON.stringify(preview.collection, null, 2)}
              </pre>
              <Typography variant="label">Environment</Typography>
              <pre className="max-h-96 overflow-auto rounded border border-[var(--border)] p-2 text-xs" tabIndex={0}>
                {JSON.stringify(preview.environment, null, 2)}
              </pre>
            </Stack>
          </details>
        </>
      ) : null}

      <Stack gap="sm">
        {saveError ? (
          <Typography variant="body" role="alert" className="text-[var(--destructive)]">
            {saveError}
          </Typography>
        ) : null}
        <Stack direction="row" gap="sm" className="flex-wrap items-center">
          <Button
            variant="solid"
            onClick={onSave}
            disabled={saving || problems.length > 0 || !preview || (savedId !== null && !dirty)}
          >
            {saving ? "Saving…" : savedId === null ? "Save collection" : "Save changes"}
          </Button>
          {ready ? (
            <>
              <Button asChild variant="outline">
                <a href={postmanExportUrl(savedId, "zip")} download>
                  Download .zip
                </a>
              </Button>
              <Button asChild variant="outline">
                <a href={postmanExportUrl(savedId, "collection")} download>
                  Collection only
                </a>
              </Button>
              <Button asChild variant="outline">
                <a href={postmanExportUrl(savedId, "environment")} download>
                  Environment only
                </a>
              </Button>
            </>
          ) : null}
        </Stack>
        <Typography variant="caption" className="text-[var(--foreground-muted)]" role="status">
          {savedId === null
            ? "Save the collection to download it. You can come back and download it again after the documentation changes."
            : dirty
              ? "You have unsaved changes. Save them to download."
              : "Saved. The download is built from the current documentation."}
        </Typography>
      </Stack>
    </Stack>
  );
}
