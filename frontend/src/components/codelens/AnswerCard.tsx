import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Check, Clock, Copy, RotateCcw, ScanSearch, User } from "lucide-react";
import type { QueryResponse } from "@/lib/api";
import { InsufficientEvidence } from "./States";
import { SourcesList } from "./SourcesList";

export function QuestionCard({ question }: { question: string }) {
  return (
    <div className="fade-up flex justify-end">
      <div className="flex max-w-[85%] items-start gap-2.5 rounded-2xl rounded-tr-sm border border-primary/25 bg-primary/10 px-4 py-3 text-foreground">
        <p className="text-sm leading-relaxed break-words">{question}</p>
        <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-primary/20 text-primary">
          <User className="size-3" />
        </span>
      </div>
    </div>
  );
}

export function AnswerCard({
  data,
  repoUrl,
  onRegenerate,
  regenerating = false,
}: {
  data: QueryResponse;
  repoUrl?: string;
  onRegenerate?: () => void;
  regenerating?: boolean;
}) {
  const [copied, setCopied] = useState(false);

  const copyAnswer = async () => {
    await navigator.clipboard?.writeText(data.answer);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const totalSeconds =
    data.timings_ms?.total != null ? (data.timings_ms.total / 1000).toFixed(1) : null;

  return (
    <div className="fade-up space-y-8">
      {data.sufficient ? (
        <section className="panel p-5 sm:p-6">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted-foreground">
              <ScanSearch className="size-3.5 text-primary" /> CodeLens Answer
            </div>
            <div className="flex items-center gap-3 text-xs text-muted-foreground">
              {totalSeconds && (
                <span className="inline-flex items-center gap-1 font-mono tabular-nums">
                  <Clock className="size-3" /> {totalSeconds}s
                </span>
              )}
              {onRegenerate && (
                <button
                  type="button"
                  onClick={onRegenerate}
                  disabled={regenerating}
                  className="inline-flex items-center gap-1 rounded-md border border-border/80 bg-surface/60 px-2 py-1 text-[11px] font-medium transition-colors hover:border-foreground/20 hover:text-foreground disabled:opacity-50"
                >
                  <RotateCcw className="size-3" /> Regenerate
                </button>
              )}
              <button
                type="button"
                onClick={copyAnswer}
                className="inline-flex items-center gap-1 rounded-md border border-border/80 bg-surface/60 px-2 py-1 text-[11px] font-medium transition-colors hover:border-foreground/20 hover:text-foreground"
              >
                {copied ? (
                  <>
                    <Check className="size-3 text-success" /> Copied
                  </>
                ) : (
                  <>
                    <Copy className="size-3" /> Copy
                  </>
                )}
              </button>
            </div>
          </div>
          <div className="prose-answer text-[15px] break-words">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{data.answer}</ReactMarkdown>
          </div>
        </section>
      ) : (
        <InsufficientEvidence />
      )}
      {data.results?.length > 0 && <SourcesList results={data.results} repoUrl={repoUrl} />}
    </div>
  );
}
