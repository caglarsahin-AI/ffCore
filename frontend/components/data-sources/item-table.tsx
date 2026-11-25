"use client";

import { ExternalLinkIcon } from "lucide-react";
import Link from "next/link";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import { FieldShell, SELECT } from "@/components/form-parts";
import { QueryError } from "@/components/screen";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollTable } from "@/components/data-sources/scroll-table";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ITEMS_PAGE, useSourceItems } from "@/lib/api/data-sources-queries";
import type { ItemFilter } from "@/lib/api/data-sources-queries";
import { externalHref } from "@/lib/external-href";

const VIEWS = ["active", "errors", "skipped", "deleted"] as const;
type View = (typeof VIEWS)[number];

function filterOf(view: View, offset: number): ItemFilter {
  if (view === "errors") return { errors: true, offset };
  if (view === "skipped") return { skipped: true, offset };
  return { state: view, offset };
}

// The source's items, a page at a time: state, Kapı 0 (skipped with its reason), the last error,
// the source's own link and "go to document" (the knowledge base page lists it). An item without
// an ACL mapping is admin-only (default_admin) and says so.
// The item in its source system, opened in a new tab; only an http(s) address is a link.
function ItemSourceLink({ url, label }: { url: string | null | undefined; label: string }) {
  const href = externalHref(url);
  if (!href) return null;
  return (
    <a href={href} target="_blank" rel="noreferrer noopener" className="text-primary" aria-label={label}>
      <ExternalLinkIcon className="size-4" />
    </a>
  );
}

export function ItemTable({ projectId, sourceId, kbId }: { projectId: string; sourceId: string; kbId: string }) {
  const t = useTranslations("DataSources.itemList");
  const tTabs = useTranslations("DataSources.tabs");
  const format = useFormatter();
  const [view, setView] = useState<View>("active");
  const [offset, setOffset] = useState(0);
  const items = useSourceItems(projectId, sourceId, filterOf(view, offset));
  const tState = useTranslations("State");

  return (
    <div className="flex flex-col gap-3">
      <FieldShell id="ds-item-view" label={t("view")}>
        {(a11y) => (
          <select
            {...a11y}
            className={`${SELECT} w-56`}
            value={view}
            onChange={(e) => {
              setView(e.target.value as View);
              setOffset(0);
            }}
          >
            {VIEWS.map((v) => (
              <option key={v} value={v}>
                {t(`views.${v}`)}
              </option>
            ))}
          </select>
        )}
      </FieldShell>
      {items.isPending && <p className="text-muted-foreground">{tState("loading")}</p>}
      {items.isError && <QueryError error={items.error} />}
      {items.data && items.data.data.length === 0 && <p className="text-muted-foreground" data-testid="data-source-items-empty">{t("empty")}</p>}
      {items.data && items.data.data.length > 0 && (
        <>
          <ScrollTable label={tTabs("items")} data-testid="data-source-items">
            <TableHeader>
              <TableRow>
                <TableHead>{t("title")}</TableHead>
                <TableHead>{t("state")}</TableHead>
                <TableHead>{t("updated")}</TableHead>
                <TableHead>{t("gate0")}</TableHead>
                <TableHead>{t("error")}</TableHead>
                <TableHead>{t("document")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.data.data.map((item) => (
                <TableRow key={item.id} data-testid="data-source-item">
                  <TableCell className="max-w-md">
                    <div className="flex items-center gap-1">
                      <span className="truncate">{item.title ?? item.external_id}</span>
                      <ItemSourceLink url={item.external_url} label={t("openInSource")} />
                    </div>
                    {item.default_admin && (
                      <Badge variant="outline" className="mt-1" title={t("adminOnlyHint")}>
                        {t("adminOnly")}
                      </Badge>
                    )}
                  </TableCell>
                  <TableCell>{t(`states.${item.state as "active"}`)}</TableCell>
                  <TableCell className="text-sm">
                    {item.external_updated_at ? format.dateTime(new Date(item.external_updated_at), { dateStyle: "short", timeStyle: "short" }) : ""}
                  </TableCell>
                  <TableCell className="text-sm">
                    {item.gate0_status && <span>{t(`gate0Statuses.${item.gate0_status as "ok"}`)}</span>}
                    {item.gate0_reason && <span className="block font-mono text-xs text-muted-foreground">{item.gate0_reason}</span>}
                  </TableCell>
                  <TableCell className="font-mono text-sm text-destructive">{item.last_error ?? ""}</TableCell>
                  <TableCell>
                    {item.document_id ? (
                      <Link className="text-primary underline-offset-4 hover:underline" href={`/knowledge-bases/${kbId}#doc-${item.document_id}`} data-testid="data-source-item-document">
                        {t("goToDocument")}
                      </Link>
                    ) : (
                      <span className="text-muted-foreground">{t("noDocument")}</span>
                    )}
                    {item.document_status && <span className="block text-xs text-muted-foreground">{item.document_status}</span>}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </ScrollTable>
          <div className="flex items-center gap-2 text-sm">
            <span>{t("range", { from: offset + 1, to: offset + items.data.data.length, total: items.data.total })}</span>
            <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - ITEMS_PAGE))}>
              {t("previous")}
            </Button>
            <Button variant="outline" size="sm" disabled={offset + ITEMS_PAGE >= items.data.total} onClick={() => setOffset(offset + ITEMS_PAGE)}>
              {t("next")}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
