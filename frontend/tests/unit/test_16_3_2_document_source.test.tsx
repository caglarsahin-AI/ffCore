// @vitest-environment jsdom
import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DocumentTable } from "@/components/document-table";

import { P, renderGov, stubApi } from "./gov-support";

// 16-3-2: the knowledge base's documents say where each came from. A synced document links to its
// data source and cannot be deleted by hand (it leaves through the source's runs, 409
// document_from_source): the delete control is shown disabled with that reason.

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const gate = { status: "ok", reason: null };

function doc(over: Record<string, unknown> = {}) {
  return {
    id: "doc1",
    kb_id: "kb1",
    filename: "el-kitabi.pdf",
    mime_sniffed: "application/pdf",
    size: 1000,
    sha256: "a".repeat(64),
    status: "indexed",
    error: null,
    page_count: 3,
    acl_roles: [],
    acl_users: [],
    metadata: {},
    version: 1,
    breadcrumb: null,
    updated_at_source: null,
    language: "tr",
    duplicate_of: null,
    gate0: gate,
    gate1: gate,
    gate2: gate,
    convert_engine: "docling",
    convert_seconds: 1.2,
    chunk_count: 4,
    source: null,
    source_url: null,
    data_source_id: null,
    attachments: [],
    ...over,
  };
}

describe("test_16_3_2_document_source", () => {
  it("names the source of a synced document and refuses its manual delete with the reason", async () => {
    stubApi({
      [`GET ${P}/knowledge-bases/kb1/documents`]: {
        data: [doc(), doc({ id: "doc2", filename: "seyahat.md", source: "confluence:POL", data_source_id: "d1" })],
        total: 2,
        limit: 20,
        offset: 0,
      },
    });
    renderGov("admin", "edit", <DocumentTable projectId="p1" kbId="kb1" />);
    const synced = await screen.findByTestId("document-seyahat.md");
    const link = within(within(synced).getByTestId("document-source")).getByRole("link");
    expect(link.getAttribute("href")).toBe("/data-sources/d1");
    expect(link.textContent).toBe("confluence:POL");
    const remove = within(synced).getByRole("button", { name: "Delete" }) as HTMLButtonElement;
    expect(remove.disabled).toBe(true);
    expect(remove.closest("[data-from-source]")?.getAttribute("title")).toMatch(/comes from a data source/);

    const uploaded = screen.getByTestId("document-el-kitabi.pdf");
    expect(within(uploaded).getByTestId("document-source").textContent).toBe("Uploaded");
    expect((within(uploaded).getByRole("button", { name: "Delete" }) as HTMLButtonElement).disabled).toBe(false);
  });
});
