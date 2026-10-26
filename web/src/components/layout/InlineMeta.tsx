import { Typography } from "@adsk/weave-shadcn";
import type { ReactNode } from "react";

type InlineMetaProps = {
  label: string;
  value: ReactNode;
};

export default function InlineMeta({ label, value }: InlineMetaProps) {
  return (
    <div className="flex flex-wrap gap-x-2 gap-y-0.5 text-sm">
      <Typography variant="label" className="text-foreground-muted">
        {label}
      </Typography>
      <span className="text-foreground">{value}</span>
    </div>
  );
}
