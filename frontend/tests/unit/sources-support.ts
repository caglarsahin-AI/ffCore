// Builders for the 16-3-2 data source component tests (16 contract shapes: DataSourceOut,
// SyncRunOut, SourceItemOut, AclMappingOut, AclGroupList).

export const DS = "/api/v1/projects/p1/data-sources";

export function source(over: Record<string, unknown> = {}) {
  return {
    id: "d1",
    project_id: "p1",
    kb_id: "kb1",
    key: "politikalar",
    name: "Policies",
    kind: "confluence",
    deployment: "server",
    config: { base_url: "https://confluence.example.internal", space_keys: ["POL"], attachments_enabled: true },
    secret: { token: "***" },
    schedule: { kind: "daily", at: "02:00" },
    sync_mode: "delta",
    prune_max_ratio: null,
    effective_prune_max_ratio: 0.2,
    text_filter: null,
    text_filter_locked: true,
    parallel_documents: 3,
    status: "active",
    last_sync_at: "2026-11-24T02:00:00Z",
    last_error: null,
    active_run: null,
    items: 120,
    created_by: "u1",
    created_at: "2026-11-20T08:00:00Z",
    updated_at: "2026-11-24T02:00:00Z",
    ...over,
  };
}

export function run(over: Record<string, unknown> = {}) {
  return {
    id: "r1",
    data_source_id: "d1",
    layer: "raw",
    mode: "full",
    trigger: "manual",
    requested_by: "u1",
    force_prune: false,
    status: "completed",
    cancel_requested: false,
    created_at: "2026-11-24T02:00:00Z",
    started_at: "2026-11-24T02:00:01Z",
    ended_at: "2026-11-24T02:01:00Z",
    total: null,
    listed: 90,
    added: 0,
    updated: 2,
    deleted: 0,
    skipped: 1,
    reused: 0,
    unchanged: 87,
    errors: [],
    count_before: 120,
    count_after: 90,
    prune_decision: "none",
    error: null,
    ...over,
  };
}

export function documentStatus(over: Record<string, unknown> = {}) {
  return { items: 120, indexed: 0, skipped: 0, failed: 0, timeout: 0, in_progress: 0, not_loaded: 0, ...over };
}

export function item(over: Record<string, unknown> = {}) {
  return {
    id: "it1",
    external_id: "page-1",
    external_url: "https://confluence.example.internal/pages/1",
    title: "Travel policy",
    external_updated_at: "2026-11-23T10:00:00Z",
    state: "active",
    gate0_status: "ok",
    gate0_reason: null,
    last_error: null,
    document_id: "doc1",
    document_status: "ready",
    default_admin: false,
    updated_at: "2026-11-24T02:00:00Z",
    attachments: [],
    ...over,
  };
}

export function mapping(over: Record<string, unknown> = {}) {
  return {
    id: "m1",
    external_group: "group:Finance",
    role: "analyst",
    user_id: null,
    created_by: "u1",
    created_at: "2026-11-20T08:00:00Z",
    ...over,
  };
}
