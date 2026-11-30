"use client";

import { useQueryClient } from "@tanstack/react-query";
import { PlusIcon, SendIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ApprovalPrompt } from "@/components/chat/approval-prompt";
import { MessageFeedback } from "@/components/chat/message-feedback";
import { QuestionBox } from "@/components/chat/question-box";
import { SourceCards } from "@/components/chat/source-cards";
import type { CitedSource } from "@/components/chat/source-cards";
import { ToolCallCard } from "@/components/chat/tool-call-card";
import { turnShownIn, useChatRun } from "@/components/chat/use-chat-run";
import { QueryError } from "@/components/screen";
import { useAccess } from "@/components/session-provider";
import { useReportError } from "@/components/use-report-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useMessages } from "@/lib/api/chat-queries";
import type { ChatMessage, ChatVote } from "@/lib/api/chat-queries";
import { errorMessageKey } from "@/lib/api/errors";
import { ROLES, hasRole } from "@/lib/access";
import type { Role } from "@/lib/access";
import { answerBadge, settledRun } from "@/lib/chat-view";

// The widget's chat (15-1): one conversation, the 11 chat's cards (sources, tools, approval,
// question, feedback) and the same run path with channel=widget. No conversation list, no memory
// panel and no console links (the widget session reaches only its own chat, channels/scope.py).
export function WidgetChat({
  projectId,
  agentKey,
  agentName,
  greeting,
  channelId,
}: {
  projectId: string;
  agentKey: string;
  agentName: string;
  greeting: string | null;
  channelId: string;
}) {
  const t = useTranslations("Chat");
  const tw = useTranslations("Widget");
  const tAccess = useTranslations("Access");
  const tErrors = useTranslations("Errors");
  const queries = useQueryClient();
  const report = useReportError();
  const { role, canWrite } = useAccess(projectId);
  const storageKey = `ffcore-widget-conversation:${channelId}`;
  const [conversationId, setConversationId] = useState<string | null>(() => {
    try {
      return sessionStorage.getItem(storageKey);
    } catch {
      return null;
    }
  });
  const [draft, setDraft] = useState("");
  const messages = useMessages(projectId, conversationId);
  const run = useChatRun({
    projectId,
    agentKey,
    channel: "widget",
    onConversation: (id) => {
      setConversationId(id);
      try {
        sessionStorage.setItem(storageKey, id);
      } catch {
        // A blocked storage only means a reload starts a new conversation.
      }
    },
    onSettle: () => void queries.invalidateQueries({ queryKey: ["projects", projectId, "chat", "messages"] }),
  });
  const stored = messages.data ?? [];
  const live = turnShownIn(run.turn, conversationId);
  const liveSettled = live && run.view.runId !== null && settledRun(stored, run.view.runId);
  const view = run.view;
  const approver: Role = ROLES.find((r) => r === view.approval?.assignTo) ?? "analyst";

  function startOver() {
    run.stop();
    setConversationId(null);
    try {
      sessionStorage.removeItem(storageKey);
    } catch {
      // nothing stored
    }
  }

  function submit(event?: React.FormEvent) {
    event?.preventDefault();
    const value = draft.trim();
    if (!value || run.busy) return;
    run.send(value, conversationId);
    setDraft("");
  }

  return (
    <section className="flex min-h-0 flex-1 flex-col" aria-label={agentName} data-testid="widget-chat">
      <div className="flex justify-end border-b px-3 py-1">
        <Button variant="ghost" size="sm" onClick={startOver} disabled={conversationId === null && !live} data-testid="widget-new">
          <PlusIcon aria-hidden />
          {t("newConversation")}
        </Button>
      </div>
      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-3 py-3" aria-live="polite">
        {conversationId === null && !live && (
          <p className="py-6 text-center text-sm whitespace-pre-wrap text-muted-foreground" data-testid="widget-welcome">
            {greeting ?? tw("welcome", { name: agentName })}
          </p>
        )}
        {messages.isError && <QueryError error={messages.error} compact />}
        {stored.map((message) => (
          <Stored key={message.id} projectId={projectId} message={message} />
        ))}
        {live && !liveSettled && (
          <>
            {run.turn?.input && !stored.some((m) => m.role === "user" && m.run_id === view.runId) && <Bubble role="user">{run.turn.input}</Bubble>}
            {run.startError ? (
              <p className="text-sm text-destructive" role="alert" data-testid="chat-start-error">
                {t("startFailed", { message: tErrors(errorMessageKey(run.startError.code)), code: run.startError.code })}
              </p>
            ) : (
              <div className="flex flex-col gap-2 rounded-2xl border bg-card px-3 py-2 text-sm text-card-foreground" data-testid="chat-live">
                {["starting", "running", "waiting_approval", "waiting_user"].includes(view.phase) && (
                  <p className="text-xs text-muted-foreground" role="status" data-testid="chat-status" data-phase={view.phase}>
                    {t(`phases.${view.phase as "running"}`)}
                  </p>
                )}
                {view.tools.map((tool) => (
                  <ToolCallCard key={tool.id} tool={tool} variant="chat" />
                ))}
                {view.answer && (
                  <p className="whitespace-pre-wrap" data-testid="chat-live-answer">
                    {view.answer}
                  </p>
                )}
                {view.phase === "waiting_approval" && view.approval && (
                  <ApprovalPrompt
                    approval={view.approval}
                    projectId={projectId}
                    variant="chat"
                    canDecide={canWrite && hasRole(role, approver)}
                    approverRole={tAccess(`roles.${approver}`)}
                    pending={run.deciding || run.busy}
                    onDecide={(decision, note) => void run.decide(decision, note).catch(report)}
                  />
                )}
                {view.phase === "waiting_user" && view.question !== null && (
                  <QuestionBox question={view.question} variant="chat" pending={run.busy} onAnswer={(answer) => void run.answer(answer).catch(report)} />
                )}
                <SourceCards sources={view.sources as CitedSource[]} variant="chat" projectId={projectId} runId={view.runId} />
                {view.error && (
                  <p className="text-sm text-destructive" role="alert" data-testid="chat-run-error">
                    {t("runFailed", { code: view.error.code })}
                  </p>
                )}
              </div>
            )}
          </>
        )}
      </div>
      <form className="flex items-end gap-2 border-t p-2" onSubmit={submit} noValidate>
        <label htmlFor="widget-input" className="sr-only">
          {t("inputLabel")}
        </label>
        <Textarea
          id="widget-input"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) submit(e);
          }}
          placeholder={t("inputPlaceholder")}
          className="max-h-32 min-h-11 flex-1 resize-none"
          data-testid="chat-input"
        />
        <Button type="submit" disabled={run.busy || !draft.trim()} aria-label={t("send")} data-testid="chat-send">
          <SendIcon aria-hidden />
        </Button>
      </form>
    </section>
  );
}

function Bubble({ role, children }: { role: "user" | "assistant"; children: React.ReactNode }) {
  const user = role === "user";
  return (
    <div className={`flex ${user ? "justify-end" : "justify-start"}`} data-testid="chat-message" data-role={role}>
      <div className={`flex max-w-[90%] flex-col gap-2 rounded-2xl px-3 py-2 text-sm ${user ? "bg-primary text-primary-foreground" : "border bg-card text-card-foreground"}`}>
        {typeof children === "string" ? <p className="whitespace-pre-wrap">{children}</p> : children}
      </div>
    </div>
  );
}

function Stored({ projectId, message }: { projectId: string; message: ChatMessage }) {
  const t = useTranslations("Chat");
  if (message.role === "user") return <Bubble role="user">{message.content}</Bubble>;
  const badge = answerBadge(message);
  const vote = (message.user_feedback as { vote?: string } | null)?.vote;
  return (
    <Bubble role="assistant">
      {badge && (
        <Badge variant={badge === "declined" ? "outline" : "secondary"} className="self-start" data-testid="chat-badge" data-kind={badge}>
          {t(`badges.${badge}`)}
        </Badge>
      )}
      <p className="whitespace-pre-wrap" data-testid="chat-answer">
        {message.content}
      </p>
      <SourceCards sources={(message.sources ?? []) as CitedSource[]} variant="chat" projectId={projectId} runId={message.run_id} />
      {message.run_id && <MessageFeedback projectId={projectId} runId={message.run_id} stored={vote === "correct" || vote === "wrong" ? (vote as ChatVote) : null} />}
    </Bubble>
  );
}
