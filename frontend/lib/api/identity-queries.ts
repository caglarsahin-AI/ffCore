"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, upload } from "@/lib/api/client";
import type { components as C03a } from "@/lib/api/schema";
import type { components } from "@/lib/api/schema-17";

// Identity calls (17; types from backend/openapi/17.yaml, users from 03a). Provider settings
// live in the installation's configuration: the console only reads their state and tests them.
type S = components["schemas"];
export type Mapping = S["MappingOut"];
export type MappingCreate = S["MappingCreate"];
export type IdentityProviders = S["IdentityProvidersOut"];
export type ProviderState = S["ProviderStatus"];
export type ProviderTest = S["ProviderTestOut"];
export type ImportReport = S["ImportReport"];
export type SignInProviders = S["SignInProviders"];
export type User = C03a["schemas"]["UserOut"];
export type UserUpdate = C03a["schemas"]["UserUpdate"];

export const identityKeys = {
  users: ["users"] as const,
  providers: ["identity-providers"] as const,
  allMappings: ["identity-mappings"] as const,
  mappings: (projectId: string) => ["projects", projectId, "identity-mappings"] as const,
};

export function useUserList() {
  return useQuery({
    queryKey: identityKeys.users,
    queryFn: () => api<C03a["schemas"]["UserList"]>("GET", "/api/v1/users").then((r) => r.data),
  });
}

export function useUpdateUser() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: UserUpdate }) => api<User>("PATCH", `/api/v1/users/${id}`, body),
    onSuccess: () => client.invalidateQueries({ queryKey: identityKeys.users }),
  });
}

// dry_run=true reports only; false writes and returns each new account's temporary password once.
export function useImportUsers() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ file, dryRun }: { file: File; dryRun: boolean }) => {
      const form = new FormData();
      form.append("file", file);
      return upload<ImportReport>(`/api/v1/users/import?dry_run=${dryRun}`, form);
    },
    onSuccess: (report) => {
      if (!report.dry_run) client.invalidateQueries({ queryKey: identityKeys.users });
    },
  });
}

export function useIdentityProviders() {
  return useQuery({
    queryKey: identityKeys.providers,
    queryFn: () => api<IdentityProviders>("GET", "/api/v1/identity-providers"),
  });
}

export function useTestIdentityProvider() {
  return useMutation({
    mutationFn: (provider: "ldap" | "oidc") =>
      api<ProviderTest>("POST", `/api/v1/identity-providers/${provider}/test`),
  });
}

export function useAllMappings() {
  return useQuery({
    queryKey: identityKeys.allMappings,
    queryFn: () => api<S["MappingList"]>("GET", "/api/v1/identity-mappings"),
  });
}

export function useProjectMappings(projectId: string) {
  return useQuery({
    queryKey: identityKeys.mappings(projectId),
    queryFn: () => api<S["MappingList"]>("GET", `/api/v1/projects/${projectId}/identity-mappings`),
  });
}

function useMappingMutation<T>(projectId: string, call: (input: T) => Promise<unknown>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: call,
    onSuccess: () => {
      client.invalidateQueries({ queryKey: identityKeys.mappings(projectId) });
      client.invalidateQueries({ queryKey: identityKeys.allMappings });
    },
  });
}

export function useAddMapping(projectId: string) {
  return useMappingMutation(projectId, (body: MappingCreate) =>
    api<Mapping>("POST", `/api/v1/projects/${projectId}/identity-mappings`, body),
  );
}

export function useRemoveMapping(projectId: string) {
  return useMappingMutation(projectId, (mappingId: string) =>
    api<void>("DELETE", `/api/v1/projects/${projectId}/identity-mappings/${mappingId}`),
  );
}
