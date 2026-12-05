// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Tool } from "@/lib/api/tools-queries";
import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

// FOLLOWUP-267 (K3): "ask on every call" sits next to "needs approval" on each action; only an
// admin with edit access changes it (the same fieldset as the other switches).
const mutate = vi.fn();
vi.mock("@/lib/api/tools-queries", () => ({
  useUpdateToolAction: () => ({ mutate, isPending: false }),
  useInvokeToolAction: () => ({ mutate: vi.fn(), isPending: false }),
}));

const { ToolActions } = await import("@/components/tool-actions");

const tool = {
  id: "t1",
  project_id: "p1",
  key: "mcp-sql",
  name: "SQL",
  kind: "mcp",
  endpoint_url: "http://mcp-sql:8000/mcp",
  auth: { type: "none" },
  status: "discovered",
  discovered_at: null,
  last_error_code: null,
  created_by: "u1",
  created_at: "",
  updated_at: "",
  actions: [
    {
      id: "a1",
      name: "run_sql",
      description: null,
      input_schema: {},
      needs_approval: true,
      approve_every_call: false,
      enabled: true,
      max_calls_per_run: null,
      timeout_s: null,
      status: "available",
      updated_at: "",
    },
  ],
} as Tool;

function show(canChange: boolean, locale: "en" | "tr" = "en") {
  render(
    <NextIntlClientProvider locale={locale} messages={locale === "en" ? en : tr}>
      <ToolActions projectId="p1" tool={tool} canChange={canChange} />
    </NextIntlClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  mutate.mockClear();
});

describe("test_267_approve_every_call", () => {
  it("shows the setting per action and sends only that field", () => {
    show(true);
    const box = screen.getByTestId("action-approve-every-call") as HTMLInputElement;
    expect(box.checked).toBe(false);
    expect(screen.getByRole("checkbox", { name: en.Tools.approveEveryCallFor.replace("{action}", "run_sql") })).toBe(box);
    expect(screen.getByRole("columnheader", { name: en.Tools.approveEveryCall })).toBeTruthy();
    fireEvent.click(box);
    expect(mutate).toHaveBeenCalledWith({ action: "run_sql", body: { approve_every_call: true } }, expect.anything());
  });

  it("is read-only without change rights", () => {
    show(false);
    const box = screen.getByTestId("action-approve-every-call") as HTMLInputElement;
    expect(box.closest("fieldset")?.disabled).toBe(true);
  });

  it("has Turkish text", () => {
    show(true, "tr");
    expect(screen.getByRole("columnheader", { name: tr.Tools.approveEveryCall })).toBeTruthy();
    expect(tr.Tools.approveEveryCall).not.toBe(en.Tools.approveEveryCall);
  });
});
