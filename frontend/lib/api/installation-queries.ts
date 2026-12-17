"use client";

import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema-04a";

// What is installed (10-7, read only). The backend asks every service with a short limit, so this
// may take a few seconds; whoever shows it has its own loading text and nothing else waits for it.
type S = components["schemas"];
export type Installation = S["InstallationOut"];
export type ComponentVersion = S["ComponentVersion"];
export type VectorStoreState = S["VectorStoreState"];
export type ConversionSettings = S["ConversionSettings"];

export function useInstallation() {
  return useQuery({
    queryKey: ["installation"],
    queryFn: () => api<Installation>("GET", "/api/v1/installation"),
  });
}
