"use client";

import { RefreshCwIcon } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useState, useSyncExternalStore } from "react";
import { toast } from "sonner";

import { SELECT } from "@/components/form-parts";
import { EmptyState, QueryError } from "@/components/screen";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useReportError } from "@/components/use-report-error";
import { WriteGate } from "@/components/write-gate";
import { useDeleteDocument, useDocuments } from "@/lib/api/knowledge-queries";
import type { KbDocument } from "@/lib/api/knowledge-queries";
import { attachmentUse, documentError, documentLayer, documentsRefetchInterval, gateReason, indexedWithAttachments } from "@/lib/knowledge";
import { isUnauthenticated } from "@/lib/login-redirect";

const PAGE_SIZES = [20, 50];
const DOCUMENT_HASH = /^#doc-([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$/;

function onHashChange(changed: () => void) {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
}

const STATUS_VARIANT = {
  indexed: "secondary",
  skipped: "outline",
  failed: "destructive",
  timeout: "destructive",
} as const;

// Documents of one knowledge base: status, layer, each gate's decision with its reason, converter
// and time, chunks, version, access. Polls while a document is in flight (shown, not hidden).
// A page at a time (10-5); `#doc-<id>` in the address opens the page of that document, until the
// user turns the page (`left`).
export function DocumentTable({ projectId, kbId }: { projectId: string; kbId: string }) {
  const t = useTranslations("Documents");
  const tState = useTranslations("State");
  const hash = useSyncExternalStore(onHashChange, () => window.location.hash, () => "");
  const [page, setPage] = useState({ limit: PAGE_SIZES[0], offset: 0, left: "" });
  const linked = hash === page.left ? null : (DOCUMENT_HASH.exec(hash)?.[1] ?? null);
  const documents = useDocuments(projectId, kbId, { limit: page.limit, offset: page.offset, documentId: linked });
  const list = documents.data;
  const rows = list?.data;
  const go = (offset: number, limit = page.limit) => setPage({ limit, offset, left: hash });
  // The page emptied (a delete, or a rebuild of the list): the last one that has documents.
  if (list && !documents.isPlaceholderData && list.total > 0 && list.offset >= list.total) {
    go(Math.floor((list.total - 1) / page.limit) * page.limit);
  }
  const found = linked !== null && rows?.some((row) => row.id === linked) ? linked : null;
  useEffect(() => {
    if (found) document.getElementById(`doc-${found}`)?.scrollIntoView({ block: "center" });
  }, [found]);
  const remove = useDeleteDocument(projectId, kbId);
  const report = useReportError();

  function onDelete(document: KbDocument) {
    if (!window.confirm(t("deleteConfirm", { name: document.filename }))) return;
    if (list) go(list.offset); // stay on this page when it was opened by the deleted document's link
    remove.mutate(document.id, { onSuccess: () => toast.success(tState("saved")), onError: report });
  }

  return (
    <div className="flex flex-col gap-3">
      {documentsRefetchInterval(rows) !== false && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status" data-testid="documents-refreshing">
          <RefreshCwIcon className="size-4 animate-spin" aria-hidden />
          {t("refreshing")}
        </p>
      )}
      {(documents.isPending || (documents.isError && isUnauthenticated(documents.error)) || (rows?.length === 0 && list!.total > 0)) && (
        <p className="text-muted-foreground">{tState("loading")}</p>
      )}
      {documents.isError && !isUnauthenticated(documents.error) && <QueryError error={documents.error} />}
      {list?.total === 0 && <EmptyState title={t("emptyTitle")} body={t("emptyBody")} />}
      {!documents.isError && list && rows && rows.length > 0 && (
        <>
          <Table data-testid="documents-table">
            <TableHeader>
              <TableRow>
                <TableHead>{t("file")}</TableHead>
                <TableHead>{t("status")}</TableHead>
                <TableHead>{t("layer")}</TableHead>
                <TableHead>{t("gates")}</TableHead>
                <TableHead>{t("converter")}</TableHead>
                <TableHead className="text-right">{t("chunks")}</TableHead>
                <TableHead className="text-right">{t("version")}</TableHead>
                <TableHead>{t("access")}</TableHead>
                <TableHead>{t("source")}</TableHead>
                <TableHead>
                  <span className="sr-only">{t("delete")}</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((document) => (
                <DocumentRow key={document.id} document={document} projectId={projectId} onDelete={onDelete} onLink={() => setPage({ ...page, left: "" })} />
              ))}
            </TableBody>
          </Table>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span data-testid="documents-range">{t("range", { from: list.offset + 1, to: list.offset + rows.length, total: list.total })}</span>
            <Button variant="outline" size="sm" disabled={list.offset === 0} onClick={() => go(Math.max(0, list.offset - page.limit))}>
              {t("previous")}
            </Button>
            <Button variant="outline" size="sm" disabled={list.offset + rows.length >= list.total} onClick={() => go(list.offset + page.limit)}>
              {t("next")}
            </Button>
            <label htmlFor="documents-per-page" className="ml-2">
              {t("perPage")}
            </label>
            <select id="documents-per-page" className={`${SELECT} w-20`} value={page.limit} onChange={(e) => go(0, Number(e.target.value))}>
              {PAGE_SIZES.map((size) => (
                <option key={size} value={size}>
                  {size}
                </option>
              ))}
            </select>
          </div>
        </>
      )}
    </div>
  );
}

function DocumentRow({
  document,
  projectId,
  onDelete,
  onLink,
}: {
  document: KbDocument;
  projectId: string;
  onDelete: (document: KbDocument) => void;
  onLink: () => void;
}) {
  const t = useTranslations("Documents");
  const tAccess = useTranslations("Access");
  const tStatus = useTranslations("SystemStatus");
  const variant = STATUS_VARIANT[document.status as keyof typeof STATUS_VARIANT] ?? "outline";
  const error = document.error ? documentError(document.error) : null;
  const open = document.acl_roles.length === 0 && document.acl_users.length === 0;
  return (
    <TableRow id={`doc-${document.id}`} data-testid={`document-${document.filename}`} data-status={document.status}>
      <TableCell className="max-w-64 align-top">
        <div className="flex flex-col gap-1">
          <span className="font-mono break-all">{document.filename}</span>
          {error && (
            <div className="flex flex-col gap-1 text-sm" role="alert" data-testid="document-error">
              <span className="font-medium text-destructive">
                {error.key ? tStatus(`codes.${error.key}`) : t("errorTitle")}
              </span>
              <details className="text-muted-foreground">
                <summary className="cursor-pointer">{t("details")}</summary>
                <pre className="mt-1 whitespace-pre-wrap">{document.error}</pre>
              </details>
            </div>
          )}
          {document.attachments.length > 0 && <Attachments attachments={document.attachments} />}
        </div>
      </TableCell>
      <TableCell className="align-top">
        <Badge variant={variant}>{t(`statuses.${document.status}`)}</Badge>
      </TableCell>
      <TableCell className="align-top font-mono">{t(`layers.${documentLayer(document)}`)}</TableCell>
      <TableCell className="align-top">
        <ul className="flex flex-col gap-1 text-sm" data-testid="gates">
          {([document.gate0, document.gate1, document.gate2] as const).map((gate, number) => (
            <li key={number} data-gate={number} data-gate-status={gate.status ?? "none"}>
              <span className="text-muted-foreground">{t("gate", { number })}</span>{" "}
              {gate.status ? t(`gateStatus.${gate.status}`) : t("gateNotRun")}
              {gate.reason && <GateReason reason={gate.reason} />}
            </li>
          ))}
        </ul>
        {indexedWithAttachments(document) && (
          <p className="mt-1 text-sm" data-testid="weak-body">
            {t("weakBody")}
          </p>
        )}
        {document.duplicate_of && (
          <a className="text-sm text-primary underline-offset-4 hover:underline" href={`#doc-${document.duplicate_of}`} onClick={onLink} data-testid="duplicate-link">
            {t("duplicateLink")}
          </a>
        )}
      </TableCell>
      <TableCell className="align-top text-sm">
        {document.convert_engine && <span className="font-mono">{document.convert_engine}</span>}
        {document.convert_seconds != null && (
          <span className="block text-muted-foreground">{t("seconds", { seconds: document.convert_seconds.toFixed(1) })}</span>
        )}
      </TableCell>
      <TableCell className="text-right align-top font-mono" data-testid="document-chunks">
        {document.chunk_count}
      </TableCell>
      <TableCell className="text-right align-top font-mono">{document.version}</TableCell>
      <TableCell className="align-top text-sm" data-testid="document-access">
        {open ? t("accessOpen") : [...document.acl_roles.map((role) => tAccess(`roles.${role}`)), ...document.acl_users].join(", ")}
      </TableCell>
      <TableCell className="align-top text-sm" data-testid="document-source">
        {document.data_source_id ? (
          <Link className="font-mono text-primary underline-offset-4 hover:underline" href={`/data-sources/${document.data_source_id}`}>
            {document.source ?? t("sourceSynced")}
          </Link>
        ) : (
          <span className="text-muted-foreground">{t("sourceUpload")}</span>
        )}
      </TableCell>
      <TableCell className="text-right align-top">
        {document.data_source_id ? (
          // A synced document leaves through its source's runs (409 document_from_source, 16-3).
          <span className="inline-flex" title={t("deleteFromSource")} data-from-source="">
            <Button size="sm" variant="outline" disabled aria-describedby={`doc-${document.id}-from-source`}>
              {t("delete")}
            </Button>
            <span id={`doc-${document.id}-from-source`} className="sr-only">
              {t("deleteFromSource")}
            </span>
          </span>
        ) : (
          <WriteGate projectId={projectId}>
            <Button size="sm" variant="outline" onClick={() => onDelete(document)}>
              {t("delete")}
            </Button>
          </WriteGate>
        )}
      </TableCell>
    </TableRow>
  );
}

// 04-6: each attachment with its converter and whether its text is used, or why not.
function Attachments({ attachments }: { attachments: KbDocument["attachments"] }) {
  const t = useTranslations("Documents");
  return (
    <details className="text-sm" data-testid="document-attachments">
      <summary className="cursor-pointer text-muted-foreground">{t("attachments", { count: attachments.length })}</summary>
      <ul className="mt-1 flex flex-col gap-1">
        {attachments.map((attachment, index) => {
          const reason = attachment.gate0.reason ?? attachment.gate2.reason;
          return (
            <li key={index}>
              <span className="font-mono break-all">{attachment.name}</span>{" "}
              <span className="text-muted-foreground">
                {t(attachmentUse(attachment))}
                {attachment.convert_engine && (
                  <>
                    {" · "}
                    <span className="font-mono">{attachment.convert_engine}</span>
                  </>
                )}
              </span>
              {reason && <GateReason reason={reason} />}
            </li>
          );
        })}
      </ul>
    </details>
  );
}

// Known reasons get a sentence; unknown ones show their code as it is (never a guess).
function GateReason({ reason }: { reason: string }) {
  const t = useTranslations("Documents");
  const parsed = gateReason(reason);
  const text = parsed.key ? t(`reasons.${parsed.key}`, { arg: parsed.arg ?? "" }) : t("unknownReason", { code: parsed.code });
  return (
    <span className="block text-muted-foreground" data-reason={parsed.code}>
      {text}
    </span>
  );
}
