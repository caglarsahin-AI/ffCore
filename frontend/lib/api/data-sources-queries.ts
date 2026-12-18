"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema-16";

// Data sources (16 contract, types generated from backend/openapi/16.yaml). Reads are developer
// and up; registering, syncing and the ACL mapping are a project admin's; a network folder is
// the installation superadmin's (16-1 r1 MAJOR-1). The reported groups (16-3-2 S1) are a
// project admin's read.
type S = components["schemas"];
export type DataSource = S["DataSourceOut"];
export type DataSourceCreate = S["DataSourceCreate"];
export type DataSourceUpdate = S["DataSourceUpdate"];
export type SourceConnectionTest = S["SourceConnectionTest"];
export type SyncRequest = S["SyncRequest"];
export type SyncRun = S["SyncRunOut"];
export type SourceDocumentStatus = S["SourceDocumentStatus"];
export type SourceItem = S["SourceItemOut"];
export type SourceItemList = S["SourceItemList"];
export type AclMapping = S["AclMappingOut"];
export type AclMappingIn = S["AclMappingIn"];
export type AclGroupList = S["AclGroupList"];
export type AclGroup = S["AclGroupOut"];
export type SourceKind = DataSource["kind"];
export type SourceStatus = DataSource["status"];
export type RunStatus = SyncRun["status"];

export const SOURCE_KINDS = ["fs", "confluence", "jira", "sharepoint"] as const satisfies readonly SourceKind[];
// Kinds that may reach the internet (Atlassian Cloud, Graph): with OFFLINE=true the API answers
// 422 source_kind_unavailable; the form shows the code's text (no profile branch on screen).
export const INTERNET_KINDS = ["confluence", "jira", "sharepoint"] as const satisfies readonly SourceKind[];
// The engine's prune decisions (D4); a decision outside this list is shown as its raw code.
export const PRUNE_DECISIONS = [
  "none",
  "done",
  "forced",
  "prune_refused",
  "listing_failed",
  "count_mismatch",
  "prune_failed",
] as const;
export const WARNING_DECISIONS = ["prune_refused", "count_mismatch", "prune_failed"] as const;
export const DEFAULT_PRUNE_MAX_RATIO = 0.2; // shown when the source keeps the default
// 320b: documents of a source a run works on at once (the 16 contract: 1..8, default 3).
export const DEFAULT_PARALLEL_DOCUMENTS = 3;
export const MAX_PARALLEL_DOCUMENTS = 8;
export const ITEMS_PAGE = 100;

const base = (projectId: string) => `/api/v1/projects/${projectId}/data-sources`;

export const dataSourceKeys = {
  list: (projectId: string) => ["projects", projectId, "data-sources"] as const,
  one: (projectId: string, id: string) => ["projects", projectId, "data-sources", id] as const,
  runs: (projectId: string, id: string) => ["projects", projectId, "data-sources", id, "runs"] as const,
  documents: (projectId: string, id: string) => ["projects", projectId, "data-sources", id, "document-status"] as const,
  run: (projectId: string, id: string, runId: string) =>
    ["projects", projectId, "data-sources", id, "runs", runId] as const,
  items: (projectId: string, id: string, filter: ItemFilter) =>
    ["projects", projectId, "data-sources", id, "items", filter] as const,
  mappings: (projectId: string, id: string) => ["projects", projectId, "data-sources", id, "acl-mappings"] as const,
  groups: (projectId: string, id: string) => ["projects", projectId, "data-sources", id, "acl-groups"] as const,
};

export type ItemFilter = { state?: "active" | "deleted"; errors?: boolean; skipped?: boolean; offset: number };

// A running sync is polled so its counters move on screen (cancellable, brief 88. satır).
const RUNNING_POLL_MS = 3000;
const isRunning = (source: DataSource | undefined) => Boolean(source?.active_run);

export function useDataSources(projectId: string) {
  return useQuery({
    queryKey: dataSourceKeys.list(projectId),
    queryFn: () => api<S["DataSourceList"]>("GET", base(projectId)).then((r) => r.data),
    refetchInterval: (query) => ((query.state.data ?? []).some(isRunning) ? RUNNING_POLL_MS : false),
  });
}

export function useDataSource(projectId: string, id: string) {
  return useQuery({
    queryKey: dataSourceKeys.one(projectId, id),
    queryFn: () => api<DataSource>("GET", `${base(projectId)}/${id}`),
    refetchInterval: (query) => (isRunning(query.state.data) ? RUNNING_POLL_MS : false),
  });
}

export function useSyncRuns(projectId: string, id: string, running: boolean) {
  return useQuery({
    queryKey: dataSourceKeys.runs(projectId, id),
    queryFn: () => api<S["SyncRunList"]>("GET", `${base(projectId)}/${id}/runs?limit=50`).then((r) => r.data),
    refetchInterval: running ? RUNNING_POLL_MS : false,
  });
}

export function useSourceDocumentStatus(projectId: string, id: string, running: boolean) {
  return useQuery({
    queryKey: dataSourceKeys.documents(projectId, id),
    queryFn: () => api<SourceDocumentStatus>("GET", `${base(projectId)}/${id}/document-status`),
    refetchInterval: running ? RUNNING_POLL_MS : false,
  });
}

// The polling stops with the last run: what it left is read once more, else the page would keep
// the numbers from a few seconds before its end (10-6). Two runs in a row are two endings.
export function useRefreshAfterRun(projectId: string, source: DataSource) {
  const client = useQueryClient();
  const last = useRef<string | undefined>(undefined);
  const current = source.active_run?.id;
  useEffect(() => {
    if (last.current !== undefined && last.current !== current) {
      for (const part of ["runs", "document-status", "items"]) {
        void client.invalidateQueries({ queryKey: [...dataSourceKeys.one(projectId, source.id), part] });
      }
    }
    last.current = current;
  }, [client, projectId, source.id, current]);
}

export function useSyncRun(projectId: string, id: string, runId: string | null) {
  return useQuery({
    queryKey: dataSourceKeys.run(projectId, id, runId ?? "-"),
    queryFn: () => api<SyncRun>("GET", `${base(projectId)}/${id}/runs/${runId}`),
    enabled: runId !== null,
  });
}

export function useSourceItems(projectId: string, id: string, filter: ItemFilter) {
  const query = new URLSearchParams({ limit: String(ITEMS_PAGE), offset: String(filter.offset) });
  if (filter.state) query.set("state", filter.state);
  if (filter.errors) query.set("errors", "true");
  if (filter.skipped) query.set("skipped", "true");
  return useQuery({
    queryKey: dataSourceKeys.items(projectId, id, filter),
    queryFn: () => api<SourceItemList>("GET", `${base(projectId)}/${id}/items?${query}`),
  });
}

export function useAclMappings(projectId: string, id: string) {
  return useQuery({
    queryKey: dataSourceKeys.mappings(projectId, id),
    queryFn: () => api<S["AclMappingList"]>("GET", `${base(projectId)}/${id}/acl-mappings`).then((r) => r.data),
  });
}

// A project admin's read (S1): asked for only when the user is one, never to show a 403.
export function useAclGroups(projectId: string, id: string, enabled: boolean) {
  return useQuery({
    queryKey: dataSourceKeys.groups(projectId, id),
    queryFn: () => api<AclGroupList>("GET", `${base(projectId)}/${id}/acl-groups`),
    enabled,
  });
}

// Every source change refreshes the list and stores the changed source.
function useSourceMutation<T>(projectId: string, call: (input: T) => Promise<DataSource | undefined>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: call,
    onSuccess: (source) => {
      void client.invalidateQueries({ queryKey: dataSourceKeys.list(projectId), exact: true });
      if (source) client.setQueryData(dataSourceKeys.one(projectId, source.id), source);
    },
  });
}

export function useCreateDataSource(projectId: string) {
  return useSourceMutation(projectId, (body: DataSourceCreate) => api<DataSource>("POST", base(projectId), body));
}

export function useUpdateDataSource(projectId: string) {
  return useSourceMutation(projectId, ({ id, body }: { id: string; body: DataSourceUpdate }) =>
    api<DataSource>("PATCH", `${base(projectId)}/${id}`, body),
  );
}

export function useDeleteDataSource(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<undefined>("DELETE", `${base(projectId)}/${id}`),
    onSuccess: () => client.invalidateQueries({ queryKey: dataSourceKeys.list(projectId) }),
  });
}

export function useTestDataSource(projectId: string) {
  return useMutation({
    mutationFn: (id: string) => api<SourceConnectionTest>("POST", `${base(projectId)}/${id}/test`),
  });
}

export function useSyncDataSource(projectId: string, id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: SyncRequest) => api<SyncRun>("POST", `${base(projectId)}/${id}/sync`, body),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: dataSourceKeys.one(projectId, id) });
      void client.invalidateQueries({ queryKey: dataSourceKeys.runs(projectId, id) });
    },
  });
}

// FOLLOWUP-273: a project admin queues an emptying run (no request to the source); the source
// can be deleted once it has finished.
export function useEmptyDataSource(projectId: string, id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api<SyncRun>("POST", `${base(projectId)}/${id}/empty`),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: dataSourceKeys.one(projectId, id) });
      void client.invalidateQueries({ queryKey: dataSourceKeys.runs(projectId, id) });
    },
  });
}

export function useCancelRun(projectId: string, id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (runId: string) => api<SyncRun>("POST", `${base(projectId)}/${id}/runs/${runId}/cancel`),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: dataSourceKeys.one(projectId, id) });
      void client.invalidateQueries({ queryKey: dataSourceKeys.runs(projectId, id) });
    },
  });
}

export function usePutAclMappings(projectId: string, id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (mappings: AclMappingIn[]) =>
      api<S["AclMappingList"]>("PUT", `${base(projectId)}/${id}/acl-mappings`, { mappings }).then((r) => r.data),
    onSuccess: (rows) => {
      client.setQueryData(dataSourceKeys.mappings(projectId, id), rows);
      void client.invalidateQueries({ queryKey: dataSourceKeys.groups(projectId, id) });
    },
  });
}
