import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";

export type AiStatus = {
  feature_ai?: boolean;
  provider?: string;
  provider_resolved?: string | null;
  cli_available?: boolean;
  cli_version?: string | null;
  key_set?: boolean;
  available?: boolean;
  disclosure_acknowledged?: boolean;
  prompt_templates?: Record<string, string>;
};

export function useAiStatus() {
  return useQuery({
    queryKey: ["ai-status"],
    queryFn: () => api<AiStatus>("/api/ai/status"),
  });
}
