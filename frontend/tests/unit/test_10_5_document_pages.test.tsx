// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DocumentTable } from "@/components/document-table";
import { ReindexStatusView } from "@/components/reindex-status";

import { useKnowledgeBase } from "@/lib/api/knowledge-queries";

import { P, renderGov, stubApi } from "./gov-support";
import type { Call } from "./gov-support";

vi.mock("@/lib/knowledge", async (original) => ({ ...(await original<typeof import("@/lib/knowledge")>()), REINDEX_POLL_MS: 20 }));

const DOCS = `${P}/knowledge-bases/kb1/documents`;
const gate = { status: "ok", reason: null };
const uuid = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

function doc(n: number, over: Record<string, unknown> = {}) {
  return {
    id: uuid(n), kb_id: "kb1", filename: `d${n}.md`, mime_sniffed: "text/markdown", size: 1, sha256: "a".repeat(64),
    status: "indexed", error: null, page_count: 1, acl_roles: [], acl_users: [], metadata: {}, version: 1, breadcrumb: null,
    updated_at_source: null, language: "tr", duplicate_of: null, gate0: gate, gate1: gate, gate2: gate, convert_engine: null,
    convert_seconds: null, chunk_count: 1, source: null, source_url: null, data_source_id: null, attachments: [], ...over,
  };
}

// A list the way the backend pages it, `document_id` included.
function backend(rows: ReturnType<typeof doc>[]) {
  const calls = stubApi({
    [`GET ${DOCS}`]: ({ search }: Call) => {
      const limit = Number(search.get("limit"));
      let offset = Number(search.get("offset") ?? 0);
      const at = rows.findIndex((row) => row.id === search.get("document_id"));
      if (at >= 0) offset = Math.floor(at / limit) * limit;
      return { data: rows.slice(offset, offset + limit), total: rows.length, limit, offset };
    },
    ...Object.fromEntries(rows.map((row) => [`DELETE ${DOCS}/${row.id}`, () => (rows.splice(rows.indexOf(row), 1), null)])),
  });
  return calls;
}

const many = (count: number) => Array.from({ length: count }, (_, i) => doc(i + 1));
const table = () => renderGov("admin", "edit", <DocumentTable projectId="p1" kbId="kb1" />);
const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;
const range = (text: string) => waitFor(() => expect(screen.getByTestId("documents-range").textContent).toBe(text));

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => {
  cleanup();
  window.location.hash = "";
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("test_10_5_document_pages", () => {
  it("shows 20 documents and goes to the last page and back", async () => {
    const calls = backend(many(45));
    table();
    await range("1-20 of 45");
    expect(screen.getAllByTestId(/^document-d\d+\.md$/)).toHaveLength(20);
    expect(button("Previous").disabled).toBe(true);
    fireEvent.click(button("Next"));
    await range("21-40 of 45");
    fireEvent.click(button("Next"));
    await range("41-45 of 45");
    expect(button("Next").disabled).toBe(true);
    fireEvent.click(button("Previous"));
    await range("21-40 of 45");
    expect(calls.every((call) => call.search.get("limit") === "20")).toBe(true);
  });

  it("shows 50 documents per page when asked, from the first page", async () => {
    backend(many(60));
    table();
    await range("1-20 of 60");
    fireEvent.click(button("Next"));
    await range("21-40 of 60");
    fireEvent.change(screen.getByLabelText("Per page"), { target: { value: "50" } });
    await range("1-50 of 60");
  });

  it("goes back a page when the last document of a page is deleted", async () => {
    vi.stubGlobal("confirm", () => true);
    backend(many(21));
    table();
    await range("1-20 of 21");
    fireEvent.click(button("Next"));
    await range("21-21 of 21");
    fireEvent.click(button("Delete"));
    await range("1-20 of 20");
  });

  it("says that there is no document only when there is none", async () => {
    backend([]);
    table();
    expect(await screen.findByText("No documents yet")).toBeTruthy();
    expect(screen.queryByTestId("documents-range")).toBeNull();
  });

  it("opens the page of the document that the address names", async () => {
    window.location.hash = `#doc-${uuid(43)}`;
    backend(many(45));
    table();
    await range("41-45 of 45");
    expect(Element.prototype.scrollIntoView).toHaveBeenCalledTimes(1);
    fireEvent.click(button("Previous"));
    await range("21-40 of 45");
  });

  it("a duplicate leads to its original on another page, again and again", async () => {
    backend([...many(44), doc(45, { duplicate_of: uuid(2) })]);
    table();
    await range("1-20 of 45");
    for (let i = 0; i < 2; i++) {
      fireEvent.click(button("Next"));
      await range("21-40 of 45");
      fireEvent.click(button("Next"));
      await range("41-45 of 45");
      fireEvent.click(screen.getByTestId("duplicate-link"));
      await range("1-20 of 45");
    }
  });
});

const AT = "2026-12-16T08:00:00Z";
const status = (over: Record<string, unknown> = {}) =>
  ({
    job_id: "j", layer: "gold", full: true, preset: null, status: "running", documents: 1200, done: 300, failed: 0,
    requested_at: AT, started_at: AT, updated_at: new Date().toISOString(), finished_at: null, error: null, locked: true, ...over,
  }) as React.ComponentProps<typeof ReindexStatusView>["status"];

function view(over: Record<string, unknown>, locale: "en" | "tr" = "en") {
  renderGov("admin", "edit", <ReindexStatusView status={status(over)} />, { locale });
  return { box: screen.getByTestId("reindex-status"), state: screen.getByRole("status").textContent };
}

describe("test_10_5_reindex_status", () => {
  it.each([
    [{ status: "queued", done: 0, started_at: null }, "Waiting to start"],
    [{}, "Running"],
    [{ status: "completed", done: 1200, finished_at: AT }, "Completed"],
    [{ status: "completed", done: 1200, failed: 7, finished_at: AT }, "Finished, 7 documents failed"],
    [{ status: "failed", finished_at: AT, error: "vector_store_unavailable" }, "Stopped before the end"],
  ])("%o", (over, text) => {
    expect(view(over).state).toBe(text);
  });

  it("shows the layer, the scope, the counts and the code", () => {
    const { box } = view({ status: "failed", failed: 3, error: "vector_store_unavailable", finished_at: AT });
    for (const text of ["gold", "All documents with text", "300 / 1,200", "vector_store_unavailable"]) {
      expect(box.textContent).toContain(text);
    }
    expect(screen.getByTestId("reindex-failed").textContent).toBe("3");
  });

  it.each([
    [{ layer: "gold", full: false }, "Indexed documents only"],
    [{ layer: "silver", full: true }, "All documents"],
    [{ layer: "silver", full: false }, "Failed, timed-out, waiting and unfinished documents only"],
    [{ layer: "silver", preset: "timeout" }, "timeout"],
  ])("names the documents of %o", (over, text) => {
    view(over);
    expect(screen.getByTestId("reindex-scope").textContent).toContain(text);
  });

  it("says when nothing moved for ten minutes, and only while the rebuild is open", () => {
    const old = new Date(Date.now() - 11 * 60_000).toISOString();
    view({ updated_at: old });
    expect(screen.getByTestId("reindex-stale").textContent).toMatch(/No activity for 10 minutes/);
    cleanup();
    view({ updated_at: old, status: "completed" });
    expect(screen.queryByTestId("reindex-stale")).toBeNull();
  });

  it("follows a rebuild to its end by itself, then reads the documents again and stops", async () => {
    let reads = 0;
    const calls = stubApi({
      [`GET ${P}/knowledge-bases/kb1`]: () => {
        reads += 1;
        return { id: "kb1", last_reindex: status(reads < 3 ? { done: reads } : { status: "completed", done: 1200 }) };
      },
      [`GET ${DOCS}`]: { data: [doc(1)], total: 1, limit: 20, offset: 0 },
    });
    function Page() {
      const { data } = useKnowledgeBase("p1", "kb1");
      return (
        <>
          {data?.last_reindex && <ReindexStatusView status={data.last_reindex} />}
          <DocumentTable projectId="p1" kbId="kb1" />
        </>
      );
    }
    renderGov("admin", "edit", <Page />);
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("Completed"));
    const documentReads = () => calls.filter((call) => call.path === DOCS).length;
    await waitFor(() => expect(documentReads()).toBe(2));
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(reads).toBe(3);
  });

  it("gives a reader without the counts no claim about them", () => {
    const hidden = { documents: null, done: null, failed: null, finished_at: AT };
    const { box, state } = view({ status: "completed", ...hidden });
    expect(state).toBe("Finished");
    expect(box.textContent).toContain("Only a project administrator sees");
    expect(screen.queryByTestId("reindex-done")).toBeNull();
    expect(screen.queryByTestId("reindex-failed")).toBeNull();
  });

  it("is written in Turkish too", () => {
    expect(view({ status: "completed", failed: 7, finished_at: AT }, "tr").state).toBe("Bitti, 7 belge başarısız");
  });
});
