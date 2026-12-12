import { useEffect, useRef, useState } from "react";
import { FolderUp, Github, PanelLeft, Trash2 } from "lucide-react";
import {
  ApiError,
  indexRepository,
  queryRepository,
  uploadRepository,
  type ApiErrorKind,
  type HistoryTurn,
  type UploadedFilePayload,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Hero } from "./Hero";
import { RepositoryInput } from "./RepositoryInput";
import { FileUploadInput } from "./FileUploadInput";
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

const DEMO_REPOS = [
  {
    label: "Gajendra-Saini/testingcodelens",
    url: "https://github.com/Gajendra-Saini/testingcodelens",
  },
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

function getChatIdFromUrl(): string | null {
  if (typeof window === "undefined") return null;
  return new URLSearchParams(window.location.search).get("chat");
}

function setChatIdInUrl(chatId: string | null) {
  if (typeof window === "undefined") return;
  const url = new URL(window.location.href);
  if (chatId) {
    url.searchParams.set("chat", chatId);
  } else {
    url.searchParams.delete("chat");
  }
  const next = `${url.pathname}${url.search}`;
  if (`${window.location.pathname}${window.location.search}` !== next) {
    window.history.pushState({ chatId }, "", next);
  }
}

export function Workspace() {
  const [conversations, setConversations] = useState<Conversation[]>(() => loadConversations());
  const [activeId, setActiveId] = useState<string | null>(() => {
    const fromUrl = getChatIdFromUrl();
    if (!fromUrl) return null;
    const saved = loadConversations();
    return saved.some((c) => c.id === fromUrl) ? fromUrl : null;
  });
  const [switching, setSwitching] = useState(false);
  const [inputMode, setInputMode] = useState<"github" | "upload">("github");
  const [desktopSidebarOpen, setDesktopSidebarOpen] = useState(true);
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

  useEffect(() => {
    const onPopState = () => {
      const chatId = getChatIdFromUrl();
      setActiveId(chatId);
      setSwitching(false);
      setJustIndexed(false);
    };
    const onGoHome = () => {
      setActiveId(null);
      setSwitching(false);
      setJustIndexed(false);
      setIndexError(null);
      setChatIdInUrl(null);
    };
    window.addEventListener("popstate", onPopState);
    window.addEventListener("codelens:go-home", onGoHome);
    return () => {
      window.removeEventListener("popstate", onPopState);
      window.removeEventListener("codelens:go-home", onGoHome);
    };
  }, []);

  const selectConversation = (id: string | null) => {
    setActiveId(id);
    setSwitching(false);
    setJustIndexed(false);
    setIndexError(null);
    setChatIdInUrl(id);
  };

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
      selectConversation(newConv.id);
      setJustIndexed(true);
      setQuestion("");
    } catch (e) {
      setIndexError(kindOf(e));
      setIndexErrorDetail(detailOf(e));
    } finally {
      setIndexing(false);
    }
  };

  const executeQuery = async (
    convId: string,
    repoId: string,
    entryId: string,
    q: string,
    history: HistoryTurn[] = [],
  ) => {
    for (let attempt = 1; attempt <= MAX_AUTO_ATTEMPTS; attempt++) {
      updateMessages(convId, (prev) =>
        prev.map((item) =>
          item.id === entryId
            ? { ...item, status: "loading", attempt, error: undefined, errorDetail: undefined }
            : item,
        ),
      );

      try {
        const res = await queryRepository(repoId, q, history);
        updateMessages(convId, (prev) =>
          prev.map((item) =>
            item.id === entryId ? { ...item, status: "done", answer: res } : item,
          ),
        );
        return;
      } catch (e) {
        const kind = kindOf(e);
        const detail = detailOf(e);
        const canRetry =
          (kind === "unavailable" || kind === "llm_unavailable") &&
          attempt < MAX_AUTO_ATTEMPTS;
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

  const recentHistoryFor = (messages: QaEntry[], excludeId?: string): HistoryTurn[] =>
    messages
      .filter((m) => m.id !== excludeId && m.status === "done" && m.answer?.sufficient)
      .slice(-3)
      .map((m) => ({ question: m.question, answer: m.answer!.answer }));

  const runQuery = async (q = question.trim()) => {
    if (!activeConv || !q || asking) return;
    const entryId = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    const history = recentHistoryFor(activeConv.messages);
    setJustIndexed(false);
    setQuestion("");
    updateMessages(activeConv.id, (prev) => [
      ...prev,
      { id: entryId, question: q, status: "loading", attempt: 1 },
    ]);
    setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }), 60);
    await executeQuery(activeConv.id, activeConv.repoData.repository_id, entryId, q, history);
  };

  const retryEntry = (entry: QaEntry) => {
    if (!activeConv || asking) return;
    const history = recentHistoryFor(activeConv.messages, entry.id);
    void executeQuery(activeConv.id, activeConv.repoData.repository_id, entry.id, entry.question, history);
  };

  const deleteConversation = (convId: string) => {
    if (asking && activeId === convId) return;
    setConversations((prev) => {
      const next = prev.filter((c) => c.id !== convId);
      if (activeId === convId) {
        const nextId = next[0]?.id ?? null;
        setActiveId(nextId);
        setChatIdInUrl(nextId);
      }
      return next;
    });
  };

  const clearCurrentMessages = () => {
    if (!activeConv || asking) return;
    updateMessages(activeConv.id, () => []);
  };

  const goHome = () => {
    setActiveId(null);
    setSwitching(false);
    setJustIndexed(false);
    setIndexError(null);
    setMobileSidebarOpen(false);
    setChatIdInUrl(null);
  };

  const startNewRepo = () => {
    setSwitching(true);
    setIndexError(null);
    setMobileSidebarOpen(false);
  };

  const syncCurrentRepo = async () => {
    if (!activeConv || indexing || asking) return;
    setIndexing(true);
    setIndexError(null);
    setIndexErrorDetail(undefined);
    try {
      const data = await indexRepository(activeConv.repoUrl);
      setConversations((prev) =>
        prev.map((c) =>
          c.id === activeConv.id ? { ...c, repoData: data, updatedAt: Date.now() } : c,
        ),
      );
      setJustIndexed(true);
    } catch (e) {
      setIndexError(kindOf(e));
      setIndexErrorDetail(detailOf(e));
    } finally {
      setIndexing(false);
    }
  };

  const runUpload = async (projectName: string, files: UploadedFilePayload[]) => {
    setIndexing(true);
    setIndexError(null);
    setIndexErrorDetail(undefined);
    try {
      const data = await uploadRepository(projectName, files);
      const displayUrl = `upload://${projectName}`;
      const newConv: Conversation = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        repoUrl: displayUrl,
        repoData: data,
        title: shortRepoName(displayUrl),
        updatedAt: Date.now(),
        messages: [],
      };
      setConversations((prev) => [newConv, ...prev]);
      selectConversation(newConv.id);
      setJustIndexed(true);
      setQuestion("");
    } catch (e) {
      setIndexError(kindOf(e));
      setIndexErrorDetail(detailOf(e));
    } finally {
      setIndexing(false);
    }
  };

  const indexForm = (
    <div className="w-full space-y-4">
      <div className="flex justify-center">
        <div className="inline-flex rounded-lg border border-border bg-surface/60 p-1">
          <button
            type="button"
            onClick={() => { setInputMode("github"); setIndexError(null); }}
            disabled={indexing}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              inputMode === "github"
                ? "bg-background text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            <Github className="size-3.5" /> GitHub Repo
          </button>
          <button
            type="button"
            onClick={() => { setInputMode("upload"); setIndexError(null); }}
            disabled={indexing}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              inputMode === "upload"
                ? "bg-background text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            <FolderUp className="size-3.5" /> Upload Files / Folder
          </button>
        </div>
      </div>

      {inputMode === "github" ? (
        <>
          <RepositoryInput
            key={switching ? "switch" : "initial"}
            loading={indexing}
            initialValue={lastUrl.current}
            onSubmit={runIndex}
            onCancel={activeConv ? () => { setSwitching(false); setIndexError(null); } : undefined}
          />
          {!indexing && (
            <div className="flex flex-wrap items-center justify-center gap-2 pt-1 text-xs text-muted-foreground">
              <span>Try an example:</span>
              {DEMO_REPOS.map((demo) => (
                <button
                  key={demo.url}
                  type="button"
                  onClick={() => runIndex(demo.url)}
                  className="rounded-md border border-border bg-surface/60 px-2.5 py-1 font-mono text-[11px] text-foreground transition-colors hover:border-primary/40 hover:bg-surface"
                >
                  {demo.label}
                </button>
              ))}
            </div>
          )}
        </>
      ) : (
        <FileUploadInput
          loading={indexing}
          onSubmit={runUpload}
          onCancel={activeConv ? () => { setSwitching(false); setIndexError(null); } : undefined}
        />
      )}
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
      <div className="mx-auto flex max-w-6xl gap-6 pt-6">
        {conversations.length > 0 && (
          <ConversationSidebar
            conversations={conversations}
            activeId={activeId}
            onSelect={(id) => selectConversation(id)}
            onNewChat={goHome}
            onDelete={deleteConversation}
            desktopOpen={desktopSidebarOpen}
            mobileOpen={mobileSidebarOpen}
            onCloseMobile={() => setMobileSidebarOpen(false)}
          />
        )}
        <div className="mx-auto flex max-w-2xl flex-1 flex-col items-center gap-12 pt-10 sm:pt-16">
          {conversations.length > 0 && (
            <div className="flex w-full items-center justify-start lg:hidden">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setMobileSidebarOpen(true)}
                className="gap-2"
              >
                <PanelLeft className="size-4" /> History ({conversations.length})
              </Button>
            </div>
          )}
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
        onSelect={(id) => selectConversation(id)}
        onNewChat={goHome}
        onDelete={deleteConversation}
        desktopOpen={desktopSidebarOpen}
        mobileOpen={mobileSidebarOpen}
        onCloseMobile={() => setMobileSidebarOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="mb-3 flex items-center justify-between gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setDesktopSidebarOpen((o) => !o)}
            className="hidden gap-2 lg:inline-flex"
          >
            <PanelLeft className="size-4" />
            {desktopSidebarOpen ? "Hide sidebar" : `History (${conversations.length})`}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setMobileSidebarOpen(true)}
            className="gap-2 lg:hidden"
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
              onHome={goHome}
              onChange={startNewRepo}
              onSync={syncCurrentRepo}
              syncing={indexing}
            />
          )}

          {justIndexed && !switching && activeConv && <IndexingStatus data={activeConv.repoData} />}

          {activeConv && !switching && activeConv.messages.length === 0 && (
            <ExampleQuestions onPick={(q) => void runQuery(q)} />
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
                  {entry.status === "done" && entry.answer && (
                    <AnswerCard
                      data={entry.answer}
                      repoUrl={activeConv.repoUrl}
                      onRegenerate={() => retryEntry(entry)}
                      regenerating={asking}
                    />
                  )}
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
