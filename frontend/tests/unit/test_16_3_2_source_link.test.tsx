// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, describe, expect, it } from "vitest";

import { SourceCards } from "@/components/chat/source-cards";
import en from "@/messages/en.json";

// 16-3-2 (16-2 S4 A): a cited source synced from Confluence, Jira or SharePoint links to the item
// in its source, in the console test panel and in the chat; only an http(s) address is a link.

afterEach(cleanup);

function show(variant: "panel" | "chat", source_url: string | null) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <NextIntlClientProvider locale="en" messages={en} timeZone="UTC">
        <SourceCards
          variant={variant}
          projectId="p1"
          runId="r1"
          sources={[{ n: 1, kb_key: "pol", chunk_id: "c1", document_name: "Travel policy", source_url }]}
        />
      </NextIntlClientProvider>
    </QueryClientProvider>,
  );
}

describe("test_16_3_2_source_link", () => {
  for (const variant of ["panel", "chat"] as const) {
    it(`links a ${variant} card to the item in its source`, () => {
      show(variant, "https://confluence.example.internal/pages/1");
      const link = screen.getByTestId("source-link") as HTMLAnchorElement;
      expect(link.href).toBe("https://confluence.example.internal/pages/1");
      expect(link.target).toBe("_blank");
      expect(link.rel).toContain("noopener");
      expect(link.textContent).toBe("Open in the source");
    });

    it(`shows no ${variant} link for a missing or non-http address`, () => {
      show(variant, "javascript:alert(1)");
      expect(screen.queryByTestId("source-link")).toBeNull();
      cleanup();
      show(variant, null);
      expect(screen.queryByTestId("source-link")).toBeNull();
    });
  }
});
