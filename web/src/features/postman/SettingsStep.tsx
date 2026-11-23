import DismissibleBanner from "@/components/DismissibleBanner";
import {
  Badge,
  BannerDescription,
  Button,
  Checkbox,
  FormControl,
  Input,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Textarea,
  Typography,
} from "@adsk/weave-shadcn";
import { useState, type ChangeEvent } from "react";
import type { PostmanPreview } from "@/api/endpoints";
import {
  AUTH_LABELS,
  AUTH_MODE_LABELS,
  FOLDER_LABELS,
  MAX_NAME,
  customVariableProblem,
  removeVariable,
  setVariable,
  type Draft,
} from "./postmanModel";

type Props = {
  draft: Draft;
  patch: (changes: Partial<Draft>) => void;
  preview: PostmanPreview | undefined;
  previewError: string;
};

export default function SettingsStep({ draft, patch, preview, previewError }: Props) {
  const [custom, setCustom] = useState({ name: "", value: "" });
  const [customError, setCustomError] = useState("");
  const rows = preview?.summary.variables ?? [];
  const override = (name: string) => draft.variables.find((v) => v.name === name);

  const addCustom = () => {
    const problem = customVariableProblem(
      custom.name.trim(),
      rows.map((r) => r.name),
    );
    if (problem) {
      setCustomError(problem);
      return;
    }
    patch({ variables: setVariable(draft.variables, custom.name.trim(), { value: custom.value }) });
    setCustom({ name: "", value: "" });
    setCustomError("");
  };

  return (
    <Stack gap="lg">
      <Stack gap="md" className="max-w-2xl">
        <FormControl
          label="Collection name"
          htmlFor="pm-name"
          required
          helperText="Shown in Postman, and used to name the downloaded files."
          error={draft.name.length > MAX_NAME}
          errorText={draft.name.length > MAX_NAME ? `At most ${MAX_NAME} characters.` : undefined}
        >
          <Input
            id="pm-name"
            value={draft.name}
            maxLength={MAX_NAME + 20}
            onChange={(e: ChangeEvent<HTMLInputElement>) => patch({ name: e.target.value })}
          />
        </FormControl>
        <FormControl label="Description" htmlFor="pm-description" helperText="Shown at the top of the collection in Postman.">
          <Textarea
            id="pm-description"
            rows={3}
            value={draft.description}
            onChange={(e: ChangeEvent<HTMLTextAreaElement>) => patch({ description: e.target.value })}
          />
        </FormControl>
        <FormControl label="Folders">
          <Select
            value={draft.folder_strategy}
            onValueChange={(v: string) => patch({ folder_strategy: v as Draft["folder_strategy"] })}
          >
            <SelectTrigger aria-label="Folders">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {Object.entries(FOLDER_LABELS).map(([value, label]) => (
                <SelectItem key={value} value={value}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </FormControl>
        <FormControl
          label="Authentication"
          helperText={
            preview
              ? `With these endpoints: ${AUTH_MODE_LABELS[preview.summary.auth_mode] ?? preview.summary.auth_mode}.`
              : undefined
          }
        >
          <Select value={draft.auth} onValueChange={(v: string) => patch({ auth: v as Draft["auth"] })}>
            <SelectTrigger aria-label="Authentication">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {Object.entries(AUTH_LABELS).map(([value, label]) => (
                <SelectItem key={value} value={value}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </FormControl>
        <label className="flex items-start gap-2">
          <Checkbox
            aria-label="Pass IDs between requests"
            checked={draft.chain_ids}
            onCheckedChange={(v: boolean | "indeterminate") => patch({ chain_ids: v === true })}
          />
          <span>
            Pass IDs between requests
            <Typography variant="caption" className="block text-[var(--foreground-muted)]">
              A list or create request that has a saved example fills in the ID that a later request
              puts in its path, such as the first project in a list. It never replaces a value you
              entered.
            </Typography>
          </span>
        </label>
      </Stack>

      <Stack gap="sm">
        <Typography variant="title" as="h3">
          Variables
        </Typography>
        <Typography variant="body" className="max-w-3xl text-[var(--foreground-muted)]">
          These go in the environment file. Leave a value empty to fill it in Postman. Secrets are never
          saved or downloaded with a value: enter them in Postman.
        </Typography>
        {previewError ? (
          <DismissibleBanner
            variant="error"
            role="alert"
            resetKey={previewError}
            notifyTitle="Collection preview failed"
            notifyDescription={previewError}
          >
            <BannerDescription>{previewError}</BannerDescription>
          </DismissibleBanner>
        ) : null}
        {!preview && !previewError ? (
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            {draft.name.trim() ? "Working out the variables…" : "Name the collection to see its variables."}
          </Typography>
        ) : null}
        {rows.length > 0 ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Value</TableHead>
                <TableHead>Rename to</TableHead>
                <TableHead className="text-right">Used by</TableHead>
                <TableHead>
                  <span className="sr-only">Actions</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => {
                const own = override(row.name);
                return (
                  <TableRow key={row.name}>
                    <TableCell>
                      <span className="font-mono">{row.name}</span>
                      {row.secret ? <Badge variant="secondary">Secret</Badge> : null}
                      {row.description ? (
                        <Typography variant="caption" className="block text-[var(--foreground-muted)]">
                          {row.description}
                        </Typography>
                      ) : null}
                    </TableCell>
                    <TableCell>
                      <Input
                        aria-label={`Value of ${row.name}`}
                        value={row.secret ? "" : (own?.value ?? row.value)}
                        disabled={row.secret}
                        placeholder={row.secret ? "Enter it in Postman" : "Fill in Postman"}
                        onChange={(e: ChangeEvent<HTMLInputElement>) =>
                          patch({ variables: setVariable(draft.variables, row.name, { value: e.target.value }) })
                        }
                      />
                    </TableCell>
                    <TableCell>
                      <Input
                        aria-label={`Rename ${row.name}`}
                        value={own?.rename_to ?? ""}
                        placeholder={row.name}
                        onChange={(e: ChangeEvent<HTMLInputElement>) =>
                          patch({
                            variables: setVariable(draft.variables, row.name, {
                              rename_to: e.target.value.trim() || null,
                            }),
                          })
                        }
                      />
                    </TableCell>
                    <TableCell className="text-right">{row.custom ? "Nothing" : `${row.used_by}`}</TableCell>
                    <TableCell>
                      {row.custom ? (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => patch({ variables: removeVariable(draft.variables, row.name) })}
                        >
                          Remove<span className="sr-only"> {row.name}</span>
                        </Button>
                      ) : null}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        ) : null}

        <Stack direction="row" gap="sm" className="flex-wrap items-end">
          <FormControl
            label="New variable name"
            htmlFor="pm-new-name"
            error={customError !== ""}
            errorText={customError || undefined}
          >
            <Input
              id="pm-new-name"
              value={custom.name}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setCustom({ ...custom, name: e.target.value })}
            />
          </FormControl>
          <FormControl label="Value" htmlFor="pm-new-value">
            <Input
              id="pm-new-value"
              value={custom.value}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setCustom({ ...custom, value: e.target.value })}
            />
          </FormControl>
          <Button variant="outline" onClick={addCustom}>
            Add variable
          </Button>
        </Stack>
      </Stack>
    </Stack>
  );
}
