import type { DataSource, RunStatus, SourceDocumentStatus, SyncRun } from "@/lib/api/data-sources-queries";
import { WARNING_DECISIONS } from "@/lib/api/data-sources-queries";

type Variant = "default" | "secondary" | "outline" | "destructive";

// A source's badge: a running sync stands out, a paused source is outlined, a source whose last
// run failed is destructive (last_error is set by the engine), an idle active source is quiet.
export function sourceState(source: DataSource): "running" | "paused" | "failed" | "idle" {
  if (source.active_run) return "running";
  if (source.status === "paused") return "paused";
  if (source.last_error) return "failed";
  return "idle";
}

export function sourceVariant(source: DataSource): Variant {
  return { running: "default", paused: "outline", failed: "destructive", idle: "secondary" }[sourceState(source)] as Variant;
}

export function runVariant(status: RunStatus): Variant {
  if (status === "failed") return "destructive";
  if (status === "completed") return "secondary";
  if (status === "cancelled") return "outline";
  return "default"; // queued / running
}

// How far a run is, in whole percent; null while nobody knows how much it has to do. The source
// may have grown since it was counted.
export function runPercent(run: Pick<SyncRun, "listed" | "total">): number | null {
  return run.total ? Math.min(100, Math.floor((run.listed / run.total) * 100)) : null;
}

export const DOCUMENT_STATES: readonly { name: Exclude<keyof SourceDocumentStatus, "items">; trouble?: boolean }[] = [
  { name: "indexed" },
  { name: "in_progress" },
  { name: "failed", trouble: true },
  { name: "timeout", trouble: true },
  { name: "skipped" },
  { name: "not_loaded" },
];

// A prune decision that needs the admin's eye (D4): refused, counts differ, or deleting failed.
export function isWarningDecision(decision: string | null | undefined): boolean {
  return decision != null && (WARNING_DECISIONS as readonly string[]).includes(decision);
}

// The schedule in words is built from message keys: DataSources.schedule.{manual,minutes,hourly,daily,weekly,monthly}.
export function scheduleValues(schedule: DataSource["schedule"]): Record<string, string | number> {
  return {
    every: schedule.every ?? 0,
    minute: String(schedule.minute ?? 0).padStart(2, "0"),
    at: schedule.at ?? "",
    weekday: schedule.weekday ?? 0,
    day: schedule.day ?? 1,
  };
}
