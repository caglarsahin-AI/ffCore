// @vitest-environment jsdom
// Reviewer probe 16-3-2 r1 (not on the branch); copied into frontend/tests/unit/.
// D  the Items tab renders the item's `external_url` (it comes from the source system): which
//    schemes become a clickable href? The chat card keeps only http(s) (`sourceHref`).
import { cleanup, fireEvent, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import DataSourcePage from "@/app/(console)/data-sources/[sourceId]/page";

import { renderGov, stubApi } from "./gov-support";
import { DS, item, mapping, run, source } from "./sources-support";

vi.mock("next/navigation", () => ({
  useParams: () => ({ sourceId: "d1" }),
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => "/data-sources/d1",
}));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const URLS = [
  "javascript:alert(document.domain)",
  "data:text/html,<script>alert(1)</script>",
  "vbscript:msgbox(1)",
  "//evil.example/x",
  "https://confluence.example.internal/pages/1",
];

describe("rv_16_3_2_item_link", () => {
  it("D: item external_url schemes", async () => {
    stubApi({
      [`GET ${DS}/d1`]: source(),
      [`GET ${DS}/d1/runs`]: { data: [run()] },
      [`GET ${DS}/d1/items`]: {
        data: URLS.map((external_url, i) => item({ id: `it${i}`, external_url, title: `T${i}` })),
        total: URLS.length,
      },
      [`GET ${DS}/d1/acl-mappings`]: { data: [mapping()] },
      [`GET ${DS}/d1/acl-groups`]: { data: [], unmapped: 0, wildcard: false },
      "GET /api/v1/projects/p1/members": { data: [] },
    });
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByRole("tab", { name: "Items" }));
    const rows = await screen.findAllByTestId("data-source-item");
    const seen = rows.map((row, i) => {
      const a = row.querySelector("a[target=_blank]");
      return [URLS[i], a ? a.getAttribute("href") : null];
    });
    console.log(`RV D ${JSON.stringify(seen)}`);
  });
});
