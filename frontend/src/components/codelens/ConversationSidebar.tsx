import { useState } from "react";
import { FolderGit2, MessageSquare, Plus, Search, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { IndexResponse } from "@/lib/api";

export interface QaEntry {
  id: string;
  question: string;
  status: "loading" | "done" | "error";
  attempt?: number;
  answer?: import("@/lib/api").QueryResponse;
  error?: import("@/lib/api").ApiErrorKind;
  errorDetail?: string;
}

export interface Conversation {
  id: string;
  repoUrl: string;
  repoData: IndexResponse;
  title: string;
  updatedAt: number;
  messages: QaEntry[];
}

export function shortRepoName(url: string): string {
  if (url.startsWith("upload://")) {
    return `Uploaded: ${url.slice("upload://".length)}`;
  }
  return url.replace(/^https?:\/\//, "").replace(/\.git$/, "").replace(/\/$/, "");
}

interface SidebarProps {
  conversations: Conversation[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onNewChat: () => void;
  onDelete: (id: string) => void;
  desktopOpen?: boolean;
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
}

export function ConversationSidebar({
  conversations,
  activeId,
  onSelect,
  onNewChat,
  onDelete,
  desktopOpen = true,
  mobileOpen = false,
  onCloseMobile,
}: SidebarProps) {
  const [search, setSearch] = useState("");
  const q = search.trim().toLowerCase();
  const filtered = q
    ? conversations.filter(
        (c) =>
          c.title.toLowerCase().includes(q) ||
          shortRepoName(c.repoUrl).toLowerCase().includes(q),
      )
    : conversations;

  const listContent = (
    <div className="flex h-full flex-col">
      <div className="space-y-2 border-b border-border p-3">
        <div className="flex items-center justify-between gap-2">
          <Button onClick={onNewChat} size="sm" className="w-full justify-start gap-2">
            <Plus className="size-4" /> New Chat
          </Button>
          {onCloseMobile && (
            <Button
              variant="ghost"
              size="icon"
              onClick={onCloseMobile}
              className="shrink-0 lg:hidden"
              aria-label="Close sidebar"
            >
              <X className="size-4" />
            </Button>
          )}
        </div>
        {conversations.length > 0 && (
          <div className="relative">
            <Search className="pointer-events-none absolute top-2.5 left-2.5 size-3.5 text-muted-foreground" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search chats..."
              className="h-8 w-full rounded-md border border-border bg-background/60 pr-2 pl-8 text-xs outline-none placeholder:text-muted-foreground/60 focus:border-primary/40"
            />
          </div>
        )}
      </div>

      <div className="flex-1 space-y-1 overflow-y-auto p-2">
        {filtered.length === 0 ? (
          <p className="px-2 py-6 text-center text-xs text-muted-foreground">
            {conversations.length === 0
              ? "Past repo conversations will appear here."
              : "No matching chats."}
          </p>
        ) : (
          filtered.map((conv) => {
            const isActive = conv.id === activeId;
            return (
              <div
                key={conv.id}
                className={`group flex items-start gap-2 rounded-lg px-2.5 py-2 text-left transition-colors ${
                  isActive
                    ? "bg-surface text-foreground ring-1 ring-border"
                    : "text-muted-foreground hover:bg-surface/60 hover:text-foreground"
                }`}
              >
                <button
                  type="button"
                  onClick={() => {
                    onSelect(conv.id);
                    onCloseMobile?.();
                  }}
                  className="min-w-0 flex-1 text-left"
                >
                  <div className="flex items-center gap-1.5">
                    <MessageSquare className="size-3.5 shrink-0 text-primary/80" />
                    <span className="truncate text-xs font-medium text-foreground">
                      {conv.title}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center gap-1.5 text-[11px] text-muted-foreground">
                    <FolderGit2 className="size-3 shrink-0" />
                    <span className="truncate font-mono">{shortRepoName(conv.repoUrl)}</span>
                  </div>
                </button>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDelete(conv.id);
                  }}
                  aria-label="Delete conversation"
                  className="rounded p-1 text-muted-foreground opacity-0 transition-opacity hover:bg-destructive/10 hover:text-destructive group-hover:opacity-100"
                >
                  <Trash2 className="size-3.5" />
                </button>
              </div>
            );
          })
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      {desktopOpen && (
        <aside className="hidden w-64 shrink-0 lg:block">
          <div className="panel sticky top-20 h-[calc(100vh-6.5rem)] overflow-hidden">
            {listContent}
          </div>
        </aside>
      )}

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-background/80 backdrop-blur-sm"
            onClick={onCloseMobile}
          />
          <aside className="relative z-50 flex h-full w-72 flex-col border-r border-border bg-background shadow-xl">
            {listContent}
          </aside>
        </div>
      )}
    </>
  );
}
