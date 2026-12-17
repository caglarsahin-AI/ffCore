"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema-04a";

// What is installed (10-7, read only). The backend asks every service with a short limit, so this
// may take a few seconds; whoever shows it has its own loading text and nothing else waits for it.
type S = components["schemas"];
export type Installation = S["InstallationOut"];
export type ComponentVersion = S["ComponentVersion"];
export type VectorStoreState = S["VectorStoreState"];
export type ConversionSettings = S["ConversionSettings"];
export type ConvertThreads = S["ConvertThreadsOut"];

export function useInstallation() {
  return useQuery({
    queryKey: ["installation"],
    queryFn: () => api<Installation>("GET", "/api/v1/installation"),
  });
}

// FOLLOWUP-339: the converter's thread count, the one value a writing superadmin changes here.
// Saving or returning to the environment's value reloads the page's data (source, CPU limit, sum).
const THREADS = "/api/v1/installation/conversion/threads";

function useThreadsMutation<T>(call: (input: T) => Promise<ConvertThreads>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: call,
    onSuccess: () => client.invalidateQueries({ queryKey: ["installation"] }),
  });
}

export function useSaveConvertThreads() {
  return useThreadsMutation((threads: number) => api<ConvertThreads>("PUT", THREADS, { threads }));
}

export function useResetConvertThreads() {
  return useThreadsMutation(() => api<ConvertThreads>("DELETE", THREADS));
}
