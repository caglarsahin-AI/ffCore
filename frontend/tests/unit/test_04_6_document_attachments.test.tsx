// @vitest-environment jsdom
import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DocumentTable } from "@/components/document-table";
import { attachmentUse, gateReason, indexedWithAttachments } from "@/lib/knowledge";
import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

import { P, renderGov, stubApi } from "./gov-support";

// 04-6: a document's attachments are listed with what became of each, and a record that is in the
// index because of its attachments says so.

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const ok = { status: "ok" as const, reason: null };
const none = { status: null, reason: null };
const weak = { status: "flagged" as const, reason: "no_prose" };
const rejected = { status: "skipped" as const, reason: "no_prose" };

const attachment = (name: string, over: Record<string, unknown> = {}) => ({
  name,
  size: 10,
  convert_engine: "email_msg",
  gate0: ok,
  gate2: ok,
  ...over,
});

const doc = (over: Record<string, unknown> = {}) => ({
  id: "doc1",
  kb_id: "kb1",
  filename: "prsim/PRSIM-1.md",
  mime_sniffed: null,
  size: 1000,
  sha256: "a".repeat(64),
  status: "indexed",
  error: null,
  page_count: null,
  acl_roles: [],
  acl_users: [],
  metadata: {},
  version: 1,
  breadcrumb: null,
  updated_at_source: null,
  language: "tr",
  duplicate_of: null,
  gate0: ok,
  gate1: ok,
  gate2: ok,
  convert_engine: "markdown",
  convert_seconds: 0.1,
  chunk_count: 4,
  source: null,
  source_url: null,
  data_source_id: null,
  attachments: [],
  ...over,
});

async function row(document: Record<string, unknown>) {
  stubApi({ [`GET ${P}/knowledge-bases/kb1/documents`]: { data: [document], total: 1, limit: 20, offset: 0 } });
  renderGov("admin", "edit", <DocumentTable projectId="p1" kbId="kb1" />);
  return within(await screen.findByTestId("document-prsim/PRSIM-1.md"));
}

describe("test_04_6_document_attachments", () => {
  it("lists each attachment with its use, converter and reason", async () => {
    const cells = await row(
      doc({
        gate2: weak,
        attachments: [
          attachment("Ek 1"),
          attachment("Ek 2", { gate2: rejected }),
          attachment("Ek 3", { gate0: { status: "skipped", reason: "file_missing" }, gate2: none, convert_engine: null }),
          attachment("Ek 4", { gate2: { status: "skipped", reason: "data_dump:log" } }),
        ],
      }),
    );
    const list = within(cells.getByTestId("document-attachments"));
    expect(list.getByText("Attachments (4)")).toBeTruthy();
    const items = list.getAllByRole("listitem", { hidden: true }).map((item) => item.textContent);
    expect(items[0]).toBe("Ek 1 text used · email_msg");
    expect(items[1]).toContain("text not used · email_msg");
    expect(items[1]).toContain("little running text");
    expect(items[2]).toBe("Ek 3 not readthe stored file is missing");
    expect(items[3]).toContain("data export (log), not prose");
    expect(cells.getByTestId("weak-body").textContent).toBe(en.Documents.weakBody);
  });

  it("says nothing about attachments when there are none", async () => {
    const cells = await row(doc({ gate2: weak }));
    expect(cells.queryByTestId("document-attachments")).toBeNull();
    expect(cells.queryByTestId("weak-body")).toBeNull();
  });

  it("derives the use from the two gates", () => {
    expect(attachmentUse({ gate0: ok, gate2: ok })).toBe("attachmentUsed");
    expect(attachmentUse({ gate0: ok, gate2: weak })).toBe("attachmentFlagged");
    expect(attachmentUse({ gate0: ok, gate2: rejected })).toBe("attachmentRejected");
    expect(attachmentUse({ gate0: ok, gate2: none })).toBe("attachmentNotRead");
    expect(indexedWithAttachments({ gate2: weak, attachments: [{ gate0: ok, gate2: rejected }] })).toBe(false);
    expect(indexedWithAttachments({ gate2: ok, attachments: [{ gate0: ok, gate2: ok }] })).toBe(false);
    expect(indexedWithAttachments({ gate2: weak, attachments: [{ gate0: ok, gate2: ok }] })).toBe(true);
  });

  it("has a sentence for every conversion result in both languages", () => {
    for (const code of ["file_missing", "skipped_empty", "error", "timeout"]) {
      const { key } = gateReason(code);
      expect(key).not.toBeNull();
      expect(en.Documents.reasons[key!]).toBeTruthy();
      expect(tr.Documents.reasons[key!]).toBeTruthy();
    }
  });
});
