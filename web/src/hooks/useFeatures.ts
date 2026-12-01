import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";

export type AppFeatures = {
  graph: boolean;
  neo4j: boolean;
  ai: boolean;
  experimental: boolean;
  coaching_decks: boolean;
  discovery: boolean;
  cms_push: boolean;
};

const DEFAULTS: AppFeatures = {
  graph: true,
  neo4j: false,
  ai: false,
  experimental: false,
  coaching_decks: false,
  discovery: false,
  cms_push: false,
};

export function useFeatures(): AppFeatures {
  const { data } = useQuery({
    queryKey: ["features"],
    queryFn: () => api<AppFeatures>("/api/system/features"),
    staleTime: 60_000,
  });
  return data ?? DEFAULTS;
}
