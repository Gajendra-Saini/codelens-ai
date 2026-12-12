import { useEffect, useRef, useState } from "react";
import { PanelLeft, Trash2 } from "lucide-react";
import {
  ApiError,
  indexRepository,
  queryRepository,
  type ApiErrorKind,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Hero } from "./Hero";
import { RepositoryInput } from "./RepositoryInput";
import { ErrorMessage, IndexingStatus, LoadingState } from "./States";
import { RepositoryHeader } from "./RepositoryHeader";
import { QuestionInput } from "./QuestionInput";
import { ExampleQuestions } from "./ExampleQuestions";
import { AnswerCard, QuestionCard } from "./AnswerCard";
import {
  ConversationSidebar,
  shortRepoName,
  type Conversation,
  type QaEntry,
} from "./ConversationSidebar";

const INDEX_STEPS = [
  "Validating public GitHub repository",
  "Cloning or pulling latest commits",
  "Parsing files with Tree-sitter AST",
  "Generating embeddings & storing in Qdrant",
];

const QUERY_STEPS = [
  "Embedding your question",
  "Running hybrid Qdrant + BM25 search",
  "Scoring relevance with cross-encoder gate",
  "Synthesizing grounded answer with Gemini",
];

const MAX_AUTO_ATTEMPTS = 3;
const RETRY_DELAY_MS = 1500;
const STORAGE_KEY = "codelens_conversations_v1";

const kindOf = (e: unknown): ApiErrorKind => (e instanceof ApiError ? e.kind : "unknown");
const detailOf = (e: unknown): string | undefined => (e instanceof ApiError ? e.detail : undefined);

function loadConversations(): Conversation[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as Conversation[];
    return parsed.map((conv) => ({
      ...conv,
      messages: conv.messages.filter((m) => m.status !== "loading"),
    }));
  } catch {
    return [];
  }
}

function saveConversations(conversations: Conversation[]) {
  try {
    const clean = conversations.map((conv) => ({
      ...conv,
      messages: conv.messages.filter((m) => m.status !== "loading"),
    }));
    localStorage.setItem(STORAGE_KEY, JSON.stringify(clean));
  } catch {
    /* ignore storage quota errors */
  }
}

export function Workspace() {
  const [conversations, setConversations] = useState<Conversation[]>(() => loadConversations());
  const [activeId, setActiveId] = useState<string | null>(() => loadConversations()[0]?.id ?? null);
  const [switching, setSwitching] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);

  const [indexing, setIndexing] = useState(false);
  const [indexError, setIndexError] = useState<ApiErrorKind | null>(null);
  const [indexErrorDetail, setIndexErrorDetail] = useState<string | undefined>(undefined);
  const [justIndexed, setJustIndexed] = useState(false);
  const lastUrl = useRef("");

  const [question, setQuestion] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  const activeConv = conversations.find((c) => c.id === activeId) ?? null;
  const asking = activeConv?.messages.some((m) => m.status === "loading") ?? false;

  useEffect(() => {
    saveConversations(conversations);
  }, [conversations]);

  const updateMessages = (convId: string, updater: (prev: QaEntry[]) => QaEntry[]) => {
    setConversations((prev) =>
      prev.map((c) => {
        if (c.id !== convId) return c;
        const nextMessages = updater(c.messages);
        const firstQuestion = nextMessages[0]?.question;
        return {
          ...c,
          title: firstQuestion ? firstQuestion.slice(0, 60) : shortRepoName(c.repoUrl),
          updatedAt: Date.now(),
          messages: nextMessages,
        };
      }),
    );
  };

  const runIndex = async (url: string) => {
    lastUrl.current = url;
    setIndexing(true);
    setIndexError(null);
    setIndexErrorDetail(undefined);
    try {
      const data = await indexRepository(url);
      const newConv: Conversation = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        repoUrl: url,
        repoData: data,
        title: shortRepoName(url),
        updatedAt: Date.now(),
        messages: [],
      };
      setConversations((prev) => [newConv, ...prev]);
      setActiveId(newConv.id);
      setSwitching(false);
      setJustIndexed(true);
      setQuestion("");
    } catch (e) {
      setIndexError(kindOf(e));
      setIndexErrorDetail(detailOf(e));
    } finally {
      setIndexing(false);
    }
  };

  const executeQuery = async (convId: string, repoId: string, entryId: string, q: string) => {
    for (let attempt = 1; attempt <= MAX_AUTO_ATTEMPTS; attempt++) {
      updateMessages(convId, (prev) =>
        prev.map((item) =>
          item.id === entryId
            ? { ...item, status: "loading", attempt, error: undefined, errorDetail: undefined }
            : item,
        ),
      );

      try {
        const res = await queryRepository(repoId, q);
        updateMessages(convId, (prev) =>
          prev.map((item) =>
            item.id === entryId ? { ...item, status: "done", answer: res } : item,
          ),
        );
        return;
      } catch (e) {
        const kind = kindOf(e);
        const detail = detailOf(e);
        const canRetry = kind === "unavailable" && attempt < MAX_AUTO_ATTEMPTS;
        if (canRetry) {
          await new Promise((r) => setTimeout(r, RETRY_DELAY_MS));
          continue;
        }
        updateMessages(convId, (prev) =>
          prev.map((item) =>
            item.id === entryId
              ? { ...item, status: "error", error: kind, errorDetail: detail }
              : item,
          ),
        );
        return;
      }
    }
  };

  const runQuery = async (q = question.trim()) => {
    if (!activeConv || !q || asking) return;
    const entryId = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setJustIndexed(false);
    setQuestion("");
    updateMessages(activeConv.id, (prev) => [
      ...prev,
      { id: entryId, question: q, status: "loading", attempt: 1 },
    ]);
    setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }), 60);
    await executeQuery(activeConv.id, activeConv.repoData.repository_id, entryId, q);
  };

  const retryEntry = (entry: QaEntry) => {
    if (!activeConv || asking) return;
    void executeQuery(activeConv.id, activeConv.repoData.repository_id, entry.id, entry.question);
  };

  const deleteConversation = (convId: string) => {
    if (asking && activeId === convId) return;
    setConversations((prev) => {
      const next = prev.filter((c) => c.id !== convId);
      if (activeId === convId) {
        setActiveId(next[0]?.id ?? null);
      }
      return next;
    });
  };

  const clearCurrentMessages = () => {
    if (!activeConv || asking) return;
    updateMessages(activeConv.id, () => []);
  };

  const startNewRepo = () => {
    setSwitching(true);
    setIndexError(null);
    setMobileSidebarOpen(false);
  };

  const indexForm = (
    <div className="space-y-4">
      <RepositoryInput
        key={switching ? "switch" : "initial"}
        loading={indexing}
        initialValue={lastUrl.current}
        onSubmit={runIndex}
        onCancel={activeConv ? () => { setSwitching(false); setIndexError(null); } : undefined}
      />
      {indexing && (
        <LoadingState
          label="Indexing repository..."
          hint="Cloning, chunking and embedding source files."
          steps={INDEX_STEPS}
        />
      )}
      {indexError && !indexing && (
        <ErrorMessage
          kind={indexError}
          detail={indexErrorDetail}
          onRetry={() => runIndex(lastUrl.current)}
        />
      )}
    </div>
  );

  if (!activeConv && !switching) {
    return (
      <div className="mx-auto flex max-w-5xl gap-6 pt-6">
        {conversations.length > 0 && (
          <ConversationSidebar
            conversations={conversations}
            activeId={activeId}
            onSelect={(id) => { setActiveId(id); setSwitching(false); }}
            onNewChat={startNewRepo}
            onDelete={deleteConversation}
            mobileOpen={mobileSidebarOpen}
            onCloseMobile={() => setMobileSidebarOpen(false)}
          />
        )}
        <div className="mx-auto flex max-w-2xl flex-1 flex-col items-center gap-12 pt-10 sm:pt-16">
          <Hero />
          {indexForm}
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-6xl gap-6 pt-6">
      <ConversationSidebar
        conversations={conversations}
        activeId={activeId}
        onSelect={(id) => { setActiveId(id); setSwitching(false); setJustIndexed(false); }}
        onNewChat={startNewRepo}
        onDelete={deleteConversation}
        mobileOpen={mobileSidebarOpen}
        onCloseMobile={() => setMobileSidebarOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="mb-4 flex items-center gap-2 lg:hidden">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setMobileSidebarOpen(true)}
            className="gap-2"
          >
            <PanelLeft className="size-4" /> History ({conversations.length})
          </Button>
        </div>

        <div className="flex-1 space-y-6">
          {switching || !activeConv ? (
            <div className="panel fade-up p-4 sm:p-5">{indexForm}</div>
          ) : (
            <RepositoryHeader
              repoUrl={activeConv.repoUrl}
              repositoryId={activeConv.repoData.repository_id}
              filesFound={activeConv.repoData.files_found}
              onChange={startNewRepo}
            />
          )}

          {justIndexed && !switching && activeConv && <IndexingStatus data={activeConv.repoData} />}

          {activeConv && !switching && activeConv.messages.length === 0 && (
            <ExampleQuestions onPick={setQuestion} />
          )}

          {activeConv && activeConv.messages.length > 0 && (
            <div className="space-y-6">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                  Conversation ({activeConv.messages.length})
                </span>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={clearCurrentMessages}
                  disabled={asking}
                  className="h-7 px-2 text-xs text-muted-foreground hover:text-foreground"
                >
                  <Trash2 className="size-3.5" /> Clear chat
                </Button>
              </div>

              {activeConv.messages.map((entry) => (
                <div key={entry.id} className="space-y-4">
                  <QuestionCard question={entry.question} />
                  {entry.status === "loading" && (
                    <LoadingState
                      label="Searching repository..."
                      hint="Retrieving relevant chunks and generating a grounded answer."
                      steps={QUERY_STEPS}
                      badge={
                        entry.attempt && entry.attempt > 1
                          ? `Retry ${entry.attempt}/${MAX_AUTO_ATTEMPTS}`
                          : undefined
                      }
                    />
                  )}
                  {entry.status === "error" && entry.error && (
                    <ErrorMessage
                      kind={entry.error}
                      detail={entry.errorDetail}
                      onRetry={() => retryEntry(entry)}
                    />
                  )}
                  {entry.status === "done" && entry.answer && <AnswerCard data={entry.answer} />}
                </div>
              ))}
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {activeConv && !switching && (
          <div className="sticky bottom-0 z-10 mt-6 border-t border-border/60 bg-background/90 pt-3 pb-4 backdrop-blur-md">
            <QuestionInput
              value={question}
              onChange={setQuestion}
              onSubmit={() => runQuery()}
              loading={asking}
              compact
            />
          </div>
        )}
      </div>
    </div>
  );
}
