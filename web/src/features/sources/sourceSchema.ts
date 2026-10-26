import { z } from "zod";

export const sourceIdSchema = z
  .string()
  .min(1)
  .max(64)
  .regex(/^[a-z0-9_]+$/, "Use lowercase letters, numbers, and underscores only");

export const sourceCreateSchema = z.object({
  id: sourceIdSchema,
  title: z.string().min(1).max(200),
  enabled: z.boolean().default(true),
});

export type SourceCreateForm = z.infer<typeof sourceCreateSchema>;
